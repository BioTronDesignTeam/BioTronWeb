// Package authclienttest provides deterministic identities for middleware tests.
package authclienttest

import (
	"context"
	"errors"
	"net/http"
	"net/url"
	"sync"
	"testing"

	"github.com/BioTronDesignTeam/BioTronWeb/go/authclient"
)

type Auth struct {
	mu       sync.Mutex
	status   int
	operator *authclient.Operator
	granted  map[string]bool
	calls    int
	last     url.Values
}

func New(t testing.TB) *Auth { t.Helper(); return &Auth{status: http.StatusUnauthorized} }
func (a *Auth) Client(appID string, options ...authclient.Option) *authclient.Client {
	lookup := func(_ context.Context, cookie string, permissions ...string) (authclient.Session, error) {
		if cookie == "" {
			return authclient.Session{}, nil
		}
		a.mu.Lock()
		defer a.mu.Unlock()
		a.calls++
		a.last = url.Values{"app": {appID}, "permission": permissions}
		if a.status == http.StatusUnauthorized || a.status == http.StatusForbidden {
			return authclient.Session{}, nil
		}
		if a.status != http.StatusOK {
			return authclient.Session{}, errors.New("GitHub unavailable")
		}
		held := map[string]bool{}
		for _, p := range permissions {
			held[p] = a.granted[p]
		}
		return authclient.Session{Operator: a.operator, Permissions: held}, nil
	}
	return authclient.New(appID, append(options, authclient.WithLookup(lookup))...)
}
func (a *Auth) SignIn(operator authclient.Operator, granted ...string) {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.status = http.StatusOK
	a.operator = &operator
	a.granted = map[string]bool{}
	for _, p := range granted {
		a.granted[p] = true
	}
}
func (a *Auth) Answer(status int) {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.status = status
	a.operator = nil
}
func (a *Auth) Calls() int            { a.mu.Lock(); defer a.mu.Unlock(); return a.calls }
func (a *Auth) LastQuery() url.Values { a.mu.Lock(); defer a.mu.Unlock(); return a.last }
