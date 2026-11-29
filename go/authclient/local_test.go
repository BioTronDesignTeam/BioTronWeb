package authclient

import (
	"context"
	"crypto/rand"
	"crypto/rsa"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func localFixture(t *testing.T, appID string) (*Client, *string, *string, *int) {
	t.Helper()
	role, state, response := "member", "active", 200
	api := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/user/42":
			_, _ = w.Write([]byte(`{"id":42,"login":"renamed"}`))
		case "/login/oauth/access_token":
			var body map[string]string
			if err := json.NewDecoder(r.Body).Decode(&body); err != nil || body["code_verifier"] == "" {
				t.Error("exchange missing PKCE verifier")
			}
			_, _ = w.Write([]byte(`{"access_token":"user-token"}`))
		case "/user":
			_, _ = w.Write([]byte(`{"id":42,"login":"renamed","name":"Member"}`))
		case "/orgs/BioTronDesignTeam/memberships/renamed":
			w.WriteHeader(response)
			_ = json.NewEncoder(w).Encode(map[string]any{"state": state, "role": role, "user": map[string]int64{"id": 42}})
		default:
			t.Errorf("unexpected GitHub request: %s", r.URL.Path)
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	t.Cleanup(api.Close)
	key, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		t.Fatal(err)
	}
	c, err := NewLocal(LocalConfig{AppID: appID, FrontendURL: "http://localhost:5174", SigningKey: strings.Repeat("x", 32),
		GitHub: GitHubOptions{AppID: "1", PrivateKey: key, ClientID: "client", ClientSecret: "secret", Org: "BioTronDesignTeam",
			CallbackURL: "http://localhost:8081/auth/github/callback", APIBase: api.URL}}, WithEvents(nil))
	if err != nil {
		t.Fatal(err)
	}
	c.local.github.orgToken = "installation-token"
	c.local.github.oauthBase = api.URL
	c.local.github.expiresAt = time.Now().Add(time.Hour)
	return c, &role, &state, &response
}

func TestLocalOAuthCallbackAdmitsOnlyTheAppsRole(t *testing.T) {
	for _, test := range []struct {
		app, role string
		allowed   bool
	}{
		{"exo-gui", "member", true}, {"exo-gui", "admin", true},
		{"sprinter", "member", false}, {"sprinter", "admin", true},
	} {
		c, role, _, _ := localFixture(t, test.app)
		*role = test.role
		mux := http.NewServeMux()
		c.Mount(mux)
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/auth/github/login", nil))
		loginCookie := w.Result().Cookies()[0]
		var claims loginClaims
		if err := c.local.parse(loginCookie.Value, "login", &claims); err != nil {
			t.Fatal(err)
		}
		r := httptest.NewRequest(http.MethodGet, "/auth/github/callback?code=code&state="+claims.State, nil)
		r.AddCookie(loginCookie)
		w = httptest.NewRecorder()
		mux.ServeHTTP(w, r)
		if w.Code != http.StatusFound {
			t.Fatalf("callback failed: %d %s", w.Code, w.Body.String())
		}
		var session *http.Cookie
		for _, cookie := range w.Result().Cookies() {
			if cookie.Name == c.local.cookie {
				session = cookie
			}
		}
		if test.allowed {
			if session == nil || session.MaxAge != 8*60*60 || session.Domain != "" || !session.HttpOnly {
				t.Fatal("missing or unsafe session cookie")
			}
			s, err := c.Lookup(context.Background(), session.String(), "live", "admin")
			if err != nil || !s.Authenticated() {
				t.Fatalf("session unusable: %v", err)
			}
		} else if session != nil || !strings.HasSuffix(w.Header().Get("Location"), "?auth=denied") {
			t.Fatal("member admitted to Sprinter")
		}
	}
}

func sessionCookie(t *testing.T, c *Client) string {
	t.Helper()
	token, err := c.local.sign(identityClaims{ID: 42, RegisteredClaims: c.local.claims("session", time.Hour)})
	if err != nil {
		t.Fatal(err)
	}
	return c.local.cookie + "=" + token
}

func TestLocalRolesAndImmediateRevocation(t *testing.T) {
	c, role, state, response := localFixture(t, "exo-gui")
	cookie := sessionCookie(t, c)
	check := func(live, commands bool) {
		t.Helper()
		s, err := c.Lookup(context.Background(), cookie, "live", "historical", "commands", "unknown")
		if err != nil || s.Can("live") != live || s.Can("historical") != live || s.Can("commands") != commands || s.Can("unknown") {
			t.Fatalf("session=%+v err=%v", s, err)
		}
	}
	check(true, false)
	*role = "admin"
	check(true, true)
	*role = "member"
	check(true, false)
	*state = "pending"
	check(false, false)
	*state = "active"
	*response = 404
	check(false, false)
	*response = 500
	if _, err := c.Lookup(context.Background(), cookie, "commands"); err == nil {
		t.Fatal("GitHub outage granted access")
	}
}

func TestLocalSprinterOwnersOnlyAndCookiesIsolated(t *testing.T) {
	sprinter, role, _, _ := localFixture(t, "sprinter")
	cookie := sessionCookie(t, sprinter)
	s, err := sprinter.Lookup(context.Background(), cookie, "admin")
	if err != nil || s.Can("admin") {
		t.Fatal("member may administer Sprinter")
	}
	*role = "admin"
	s, err = sprinter.Lookup(context.Background(), cookie, "admin", "commands")
	if err != nil || !s.Can("admin") || s.Can("commands") {
		t.Fatal("incorrect Sprinter permissions")
	}
	exo, _, _, _ := localFixture(t, "exo-gui")
	for _, raw := range []string{cookie, exo.local.cookie + "=" + strings.SplitN(cookie, "=", 2)[1], sessionCookie(t, exo) + "tampered"} {
		s, err := exo.Lookup(context.Background(), raw, "live")
		if err != nil || s.Authenticated() {
			t.Fatalf("foreign/tampered cookie accepted: %+v %v", s, err)
		}
	}
}

func TestLocalLoginStateCookieAndLogoutCSRF(t *testing.T) {
	c, _, _, _ := localFixture(t, "exo-gui")
	mux := http.NewServeMux()
	c.Mount(mux)
	w := httptest.NewRecorder()
	mux.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/auth/github/login?redirect=https://evil.example", nil))
	if w.Code != 302 || !strings.Contains(w.Header().Get("Location"), "code_challenge_method=S256") {
		t.Fatal("missing PKCE")
	}
	cookies := w.Result().Cookies()
	if len(cookies) != 1 || cookies[0].Domain != "" || !cookies[0].HttpOnly || cookies[0].MaxAge != 600 {
		t.Fatal("unsafe login cookie")
	}
	for _, path := range []string{"/auth/github/callback", "/auth/github/callback?state=wrong&code=code"} {
		r := httptest.NewRequest(http.MethodGet, path, nil)
		r.AddCookie(cookies[0])
		w = httptest.NewRecorder()
		mux.ServeHTTP(w, r)
		if w.Code != 400 {
			t.Fatalf("invalid callback accepted: %d", w.Code)
		}
	}
	w = httptest.NewRecorder()
	mux.ServeHTTP(w, httptest.NewRequest(http.MethodPost, "/auth/logout", nil))
	if w.Code != 403 {
		t.Fatal("cross-site logout accepted")
	}
	r := httptest.NewRequest(http.MethodPost, "/auth/logout", nil)
	r.Header.Set("X-Requested-With", "XMLHttpRequest")
	w = httptest.NewRecorder()
	mux.ServeHTTP(w, r)
	if w.Code != 204 || w.Result().Cookies()[0].MaxAge != -1 {
		t.Fatal("logout did not expire cookie")
	}
}

func TestLocalCookieSecurityValidation(t *testing.T) {
	fixture, _, _, _ := localFixture(t, "exo-gui")
	for _, test := range []struct {
		name, frontend, callback string
		secure, wantErr          bool
	}{
		{name: "localhost HTTP", frontend: "http://localhost:5174", callback: "http://localhost:8081/auth/github/callback"},
		{name: "loopback IP HTTP", frontend: "http://127.0.0.1:5174", callback: "http://127.0.0.1:8081/auth/github/callback"},
		{name: "IPv6 loopback HTTP", frontend: "http://[::1]:5174", callback: "http://[::1]:8081/auth/github/callback"},
		{name: "production HTTPS", frontend: "https://exo.example.com", callback: "https://exo.example.com/auth/github/callback", secure: true},
		{name: "production without secure cookies", frontend: "https://exo.example.com", callback: "https://exo.example.com/auth/github/callback", wantErr: true},
		{name: "remote frontend", frontend: "https://exo.example.com", callback: "http://localhost:8081/auth/github/callback", wantErr: true},
		{name: "remote callback", frontend: "http://localhost:5174", callback: "https://exo.example.com/auth/github/callback", wantErr: true},
		{name: "localhost lookalike", frontend: "http://localhost.example.com:5174", callback: "http://localhost:8081/auth/github/callback", wantErr: true},
		{name: "HTTPS required with secure cookies", frontend: "http://localhost:5174", callback: "http://localhost:8081/auth/github/callback", secure: true, wantErr: true},
	} {
		t.Run(test.name, func(t *testing.T) {
			cfg := fixture.local.config
			cfg.FrontendURL, cfg.GitHub.CallbackURL, cfg.Secure = test.frontend, test.callback, test.secure
			c, err := NewLocal(cfg)
			if (err != nil) != test.wantErr {
				t.Fatalf("NewLocal() error = %v, wantErr %t", err, test.wantErr)
			}
			if err != nil {
				return
			}
			for _, maxAge := range []int{600, 8 * 60 * 60, -1} {
				w := httptest.NewRecorder()
				c.local.setCookie(w, c.local.cookie, "test", maxAge)
				cookie := w.Result().Cookies()[0]
				if cookie.Secure != test.secure || !cookie.HttpOnly || cookie.Domain != "" || cookie.Path != "/" ||
					cookie.SameSite != http.SameSiteLaxMode || cookie.MaxAge != maxAge ||
					strings.HasPrefix(cookie.Name, "__Host-") != test.secure {
					t.Fatalf("unsafe cookie: %s", cookie)
				}
			}
		})
	}
}
