// Package authclient embeds GitHub sign-in and role checks in each application.
package authclient

import (
	"context"
	"errors"

	"github.com/BioTronDesignTeam/BioTronWeb/go/logclient"
)

var (
	ErrNotConfigured   = errors.New("GitHub sign-in is not configured")
	ErrUnauthenticated = errors.New("authentication required")
	ErrForbidden       = errors.New("permission required")
	ErrMissingXHR      = errors.New("X-Requested-With header required")
)

type Operator struct {
	GitHubID  int64  `json:"github_id"`
	Login     string `json:"login"`
	Name      string `json:"name"`
	AvatarURL string `json:"avatar_url"`
	IsOwner   bool   `json:"is_owner,omitempty"`
}

type Session struct {
	Operator    *Operator
	Permissions map[string]bool
}

func (s Session) Authenticated() bool        { return s.Operator != nil }
func (s Session) Can(permission string) bool { return s.Operator != nil && s.Permissions[permission] }

type LookupFunc func(context.Context, string, ...string) (Session, error)
type Client struct {
	local  *localAuth
	appID  string
	events *logclient.Client
	lookup LookupFunc
}
type Option func(*Client)

func WithEvents(events *logclient.Client) Option { return func(c *Client) { c.events = events } }

// WithLookup supplies deterministic identity responses to middleware tests.
// NewLocal always prioritizes its own validated GitHub session implementation.
func WithLookup(lookup LookupFunc) Option { return func(c *Client) { c.lookup = lookup } }

// New creates a fail-closed middleware client; production uses NewFromEnv.
func New(appID string, options ...Option) *Client {
	c := &Client{appID: appID}
	for _, option := range options {
		option(c)
	}
	return c
}
func (c *Client) With(options ...Option) *Client {
	copied := *c
	for _, option := range options {
		option(&copied)
	}
	return &copied
}
func (c *Client) AppID() string    { return c.appID }
func (c *Client) Configured() bool { return c != nil && (c.local != nil || c.lookup != nil) }
func (c *Client) Lookup(ctx context.Context, cookie string, permissions ...string) (Session, error) {
	if c.local != nil {
		return c.local.lookup(ctx, cookie, permissions...)
	}
	if c.lookup != nil {
		return c.lookup(ctx, cookie, permissions...)
	}
	return Session{}, ErrNotConfigured
}
