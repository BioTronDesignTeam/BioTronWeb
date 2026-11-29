package authclient

import (
	"context"
	"crypto/rand"
	"crypto/subtle"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/golang-jwt/jwt/v5"
)

// LocalConfig belongs to one application. Cookies never specify Domain; the
// signing key, cookie name and JWT audience isolate the two apps on localhost too.
type LocalConfig struct {
	AppID, FrontendURL, SigningKey string
	Secure                         bool
	GitHub                         GitHubOptions
}

type localAuth struct {
	config LocalConfig
	github *GitHubClient
	cookie string
}

type loginClaims struct {
	State    string `json:"state"`
	Verifier string `json:"verifier"`
	jwt.RegisteredClaims
}

type identityClaims struct {
	ID int64 `json:"github_id"`
	jwt.RegisteredClaims
}

// NewFromEnv installs authentication inside the calling backend. An incomplete
// setup fails at startup instead of silently serving an unprotected application.
func NewFromEnv(appID, frontendURL string, options ...Option) (*Client, error) {
	secure, err := strconv.ParseBool(envDefault("COOKIE_SECURE", "true"))
	if err != nil {
		return nil, errors.New("COOKIE_SECURE must be a boolean")
	}
	key, err := jwt.ParseRSAPrivateKeyFromPEM([]byte(strings.ReplaceAll(os.Getenv("GITHUB_APP_PRIVATE_KEY"), `\n`, "\n")))
	if err != nil {
		return nil, errors.New("GITHUB_APP_PRIVATE_KEY must be an RSA PEM private key")
	}
	return NewLocal(LocalConfig{
		AppID: appID, FrontendURL: frontendURL, SigningKey: os.Getenv("SESSION_SIGNING_KEY"), Secure: secure,
		GitHub: GitHubOptions{AppID: os.Getenv("GITHUB_APP_ID"), PrivateKey: key,
			ClientID: os.Getenv("GITHUB_APP_CLIENT_ID"), ClientSecret: os.Getenv("GITHUB_APP_CLIENT_SECRET"),
			CallbackURL: os.Getenv("OAUTH_CALLBACK_URL"), Org: envDefault("GITHUB_ORG", "BioTronDesignTeam")},
	}, options...)
}

func envDefault(key, fallback string) string {
	if value := strings.TrimSpace(os.Getenv(key)); value != "" {
		return value
	}
	return fallback
}

// NewLocal creates a database-free GitHub sign-in and authorization handler.
func NewLocal(cfg LocalConfig, options ...Option) (*Client, error) {
	if cfg.AppID != "exo-gui" && cfg.AppID != "sprinter" {
		return nil, errors.New("unknown application")
	}
	if len(cfg.SigningKey) < 32 {
		return nil, errors.New("SESSION_SIGNING_KEY must contain at least 32 bytes")
	}
	if cfg.GitHub.AppID == "" || cfg.GitHub.PrivateKey == nil || cfg.GitHub.ClientID == "" || cfg.GitHub.ClientSecret == "" || cfg.GitHub.Org == "" {
		return nil, errors.New("GitHub App credentials and organization are required")
	}
	for _, raw := range []string{cfg.FrontendURL, cfg.GitHub.CallbackURL} {
		u, err := url.Parse(raw)
		if err != nil || u.Host == "" || u.User != nil || u.Fragment != "" || u.RawQuery != "" {
			return nil, errors.New("invalid authentication URL")
		}
		local := u.Hostname() == "localhost" || u.Hostname() == "127.0.0.1" || u.Hostname() == "::1"
		if !cfg.Secure && !local {
			return nil, errors.New("insecure cookies are permitted only on localhost")
		}
		if u.Scheme != "https" && (u.Scheme != "http" || !local || cfg.Secure) {
			return nil, errors.New("authentication URLs require HTTPS outside local development")
		}
	}
	c := New(cfg.AppID, options...)
	c.local = &localAuth{config: cfg, github: NewGitHubClient(cfg.GitHub), cookie: strings.ReplaceAll(cfg.AppID, "-", "_") + "_session"}
	if cfg.Secure {
		c.local.cookie = "__Host-" + c.local.cookie
	}
	return c, nil
}

// Mount is called independently by ExoGUI and Sprinter on their own API mux.
func (c *Client) Mount(mux *http.ServeMux) {
	if c.local == nil {
		return
	}
	a := c.local
	mux.HandleFunc("GET /auth/github/login", a.login)
	mux.HandleFunc("GET /auth/github/callback", a.callback)
	mux.HandleFunc("POST /auth/logout", a.logout)
	mux.HandleFunc("GET /auth/me", a.me)
	mux.HandleFunc("GET /v1/check", a.check)
}

func (a *localAuth) sign(claims jwt.Claims) (string, error) {
	return jwt.NewWithClaims(jwt.SigningMethodHS256, claims).SignedString([]byte(a.config.SigningKey))
}

func (a *localAuth) parse(raw, purpose string, claims jwt.Claims) error {
	if len(raw) > 4096 {
		return errors.New("authentication cookie exceeds size limit")
	}
	_, err := jwt.ParseWithClaims(raw, claims, func(*jwt.Token) (any, error) { return []byte(a.config.SigningKey), nil },
		jwt.WithValidMethods([]string{"HS256"}), jwt.WithIssuer(a.config.AppID), jwt.WithAudience(purpose), jwt.WithExpirationRequired())
	return err
}

func (a *localAuth) claims(purpose string, ttl time.Duration) jwt.RegisteredClaims {
	now := time.Now()
	return jwt.RegisteredClaims{Issuer: a.config.AppID, Audience: jwt.ClaimStrings{purpose},
		IssuedAt: jwt.NewNumericDate(now), ExpiresAt: jwt.NewNumericDate(now.Add(ttl))}
}

func (a *localAuth) setCookie(w http.ResponseWriter, name, value string, maxAge int) {
	cookie := &http.Cookie{Name: name, Value: value, Path: "/", HttpOnly: true, //nolint:gosec // G124: NewLocal restricts Secure=false to explicit localhost development.
		Secure: true, SameSite: http.SameSiteLaxMode, MaxAge: maxAge}
	// NewLocal allows this only for explicit HTTP localhost development.
	if !a.config.Secure {
		cookie.Secure = false
	}
	http.SetCookie(w, cookie)
}

func (a *localAuth) login(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	state, verifier := randomString(), randomString()
	claims := loginClaims{State: state, Verifier: verifier, RegisteredClaims: a.claims("login", 10*time.Minute)}
	signed, err := a.sign(claims)
	if err != nil {
		http.Error(w, "Sign-in unavailable", http.StatusServiceUnavailable)
		return
	}
	a.setCookie(w, a.cookie+"_login", signed, 600)
	// The return target is configuration, never a URL supplied by the browser.
	http.Redirect(w, r, a.github.AuthCodeURL(state, verifier), http.StatusFound)
}

func randomString() string {
	var bytes [32]byte
	_, _ = rand.Read(bytes[:])
	return base64.RawURLEncoding.EncodeToString(bytes[:])
}

func (a *localAuth) callback(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	login, err := r.Cookie(a.cookie + "_login")
	a.setCookie(w, a.cookie+"_login", "", -1)
	var claims loginClaims
	if err != nil || a.parse(login.Value, "login", &claims) != nil || claims.State == "" ||
		subtle.ConstantTimeCompare([]byte(r.URL.Query().Get("state")), []byte(claims.State)) != 1 || r.URL.Query().Get("code") == "" {
		http.Error(w, "Invalid sign-in callback", http.StatusBadRequest)
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 30*time.Second)
	defer cancel()
	token, err := a.github.Exchange(ctx, r.URL.Query().Get("code"), claims.Verifier)
	if err != nil {
		http.Error(w, "GitHub sign-in unavailable", http.StatusServiceUnavailable)
		return
	}
	user, err := a.github.FetchUser(ctx, token)
	if err != nil || user == nil || user.ID <= 0 {
		http.Error(w, "GitHub sign-in unavailable", http.StatusServiceUnavailable)
		return
	}
	_, owner, member, err := a.github.OrganizationRole(ctx, user.ID)
	if err != nil {
		http.Error(w, "GitHub membership unavailable", http.StatusServiceUnavailable)
		return
	}
	if !member || (a.config.AppID == "sprinter" && !owner) {
		http.Redirect(w, r, a.config.FrontendURL+"?auth=denied", http.StatusFound)
		return
	}
	signed, err := a.sign(identityClaims{ID: user.ID, RegisteredClaims: a.claims("session", 8*time.Hour)})
	if err != nil {
		http.Error(w, "Sign-in unavailable", http.StatusServiceUnavailable)
		return
	}
	a.setCookie(w, a.cookie, signed, 8*60*60)
	http.Redirect(w, r, a.config.FrontendURL, http.StatusFound)
}

func (a *localAuth) lookup(ctx context.Context, cookieHeader string, permissions ...string) (Session, error) {
	r := &http.Request{Header: http.Header{"Cookie": []string{cookieHeader}}}
	cookie, err := r.Cookie(a.cookie)
	if err != nil {
		return Session{}, nil
	}
	var claims identityClaims
	if a.parse(cookie.Value, "session", &claims) != nil || claims.ID <= 0 {
		return Session{}, nil
	}
	// No role is trusted from a cookie, and no membership result is cached.
	// Demotions/removals therefore affect the next request, including commands.
	ctx, cancel := context.WithTimeout(ctx, 15*time.Second)
	defer cancel()
	login, owner, member, err := a.github.OrganizationRole(ctx, claims.ID)
	if err != nil {
		return Session{}, err
	}
	if !member {
		return Session{}, nil
	}
	operator := &Operator{GitHubID: claims.ID, Login: login, Name: login, IsOwner: owner}
	held := make(map[string]bool, len(permissions))
	for _, permission := range permissions {
		switch permission {
		case "live", "historical":
			held[permission] = a.config.AppID == "exo-gui"
		case "commands":
			held[permission] = a.config.AppID == "exo-gui" && owner
		case "admin":
			held[permission] = a.config.AppID == "sprinter" && owner
		}
	}
	return Session{Operator: operator, Permissions: held}, nil
}

func (a *localAuth) logout(w http.ResponseWriter, r *http.Request) {
	if r.Header.Get("X-Requested-With") != "XMLHttpRequest" {
		http.Error(w, "Request header required", http.StatusForbidden)
		return
	}
	a.setCookie(w, a.cookie, "", -1)
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(http.StatusNoContent)
}

func (a *localAuth) me(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	session, err := a.lookup(r.Context(), r.Header.Get("Cookie"))
	if err != nil {
		http.Error(w, "Membership unavailable", http.StatusServiceUnavailable)
		return
	}
	if session.Operator == nil {
		http.Error(w, "Sign in required", http.StatusUnauthorized)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	localJSON(w, session.Operator)
}

func (a *localAuth) check(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	permission := r.URL.Query().Get("permission")
	session, err := a.lookup(r.Context(), r.Header.Get("Cookie"), permission)
	if err != nil {
		http.Error(w, "Membership unavailable", http.StatusServiceUnavailable)
		return
	}
	if session.Operator == nil {
		http.Error(w, "Sign in required", http.StatusUnauthorized)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	localJSON(w, map[string]bool{"allowed": session.Can(permission)})
}

func localJSON(w http.ResponseWriter, value any) {
	body, err := json.Marshal(value)
	if err != nil {
		http.Error(w, "Invalid response", http.StatusInternalServerError)
		return
	}
	writeBody(w, http.StatusOK, body)
}

// OrganizationRole checks active membership by immutable GitHub identity. A
// pending invitation, outside collaborator or unknown role never grants access.
func (g *GitHubClient) OrganizationRole(ctx context.Context, id int64) (string, bool, bool, error) {
	login, found, err := g.currentLogin(ctx, id)
	if err != nil || !found {
		return "", false, false, err
	}
	var membership struct {
		State, Role string
		User        struct{ ID int64 }
	}
	status, err := g.appGet(ctx, "/orgs/"+url.PathEscape(g.org)+"/memberships/"+url.PathEscape(login), &membership)
	if err != nil {
		return "", false, false, err
	}
	if status == http.StatusNotFound {
		return login, false, false, nil
	}
	if status != http.StatusOK {
		return "", false, false, fmt.Errorf("github membership returned status %d", status)
	}
	if membership.User.ID != id {
		return "", false, false, errors.New("GitHub membership belongs to a different account")
	}
	member := membership.State == "active" && (membership.Role == "member" || membership.Role == "admin")
	return login, member && membership.Role == "admin", member, nil
}
