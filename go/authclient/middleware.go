package authclient

import (
	"context"
	"encoding/json"
	"errors"
	"log"
	"net/http"
	"strings"

	"github.com/BioTronDesignTeam/BioTronWeb/go/logclient"
	"github.com/BioTronDesignTeam/BioTronWeb/go/logclient/httplog"
)

// refusal is one request the client turned away.
type refusal struct {
	// Status is 401 (sign in), 403 (signed in, not permitted, or a mutating
	// request without X-Requested-With), or 503 (GitHub membership could not be checked).
	Status int
	// Message is the body's error text.
	Message string
	// Permission is the permission the route asked for, if any.
	Permission string
	// Err is the cause: ErrUnauthenticated, ErrForbidden, ErrMissingXHR, or
	// the outage. Require has already recorded it with httplog.SetError.
	Err error
}

type sessionKey struct{}

// Require builds middleware that lets a request through only if its session
// holds permission on this tool.
//
// Wrap a whole prefix, not single handlers, so a route added under it later
// cannot forget the check:
//
//	mux.Handle("/v1/admin/", authz.Require("admin")(admin))
//
// The answers:
//
//	mutating method without X-Requested-With  -> 403, before GitHub is asked
//	no cookie, or an invalid session    -> 401 (sign in)
//	signed in without the permission          -> 403
//	GitHub unavailable or auth unconfigured   -> 503 (fail closed, never open)
//
// A request let through carries the session (SessionFrom, OperatorFrom), and
// its request event names the operator.
func (c *Client) Require(permission string) func(http.Handler) http.Handler {
	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Cache-Control", "no-store")
			// A form on another site cannot set this header, and a browser
			// preflights a request that does, so it stops a cross-site post.
			if mutating(r.Method) && r.Header.Get("X-Requested-With") != "XMLHttpRequest" {
				c.refuse(w, r, refusal{http.StatusForbidden, "X-Requested-With header required", permission, ErrMissingXHR})
				return
			}
			session, err := c.Lookup(r.Context(), r.Header.Get("Cookie"), permission)
			if err != nil {
				c.unavailable(w, r, permission, err)
				return
			}
			if !session.Authenticated() {
				c.refuse(w, r, refusal{http.StatusUnauthorized, "authentication required", permission, ErrUnauthenticated})
				return
			}
			if !session.Can(permission) {
				c.refuse(w, r, refusal{http.StatusForbidden, "permission required", permission, ErrForbidden})
				return
			}
			httplog.SetActor(r, session.Operator.Login)
			next.ServeHTTP(w, r.WithContext(context.WithValue(r.Context(), sessionKey{}, session)))
		})
	}
}

// StatusField names the JSON field that reports one permission in the status
// body, such as {Permission: "write", Field: "can_write"}.
type StatusField struct {
	Permission string
	Field      string
}

// StatusHandler serves the /v1/auth/status a tool's frontend reads to draw
// itself:
//
//	{"operator": {...}, "can_write": true, "permissions": {"write": true}, ...extra}
//
// operator is left out when no one is signed in. Each field reports its
// permission; permissions repeats them by name; extra adds the tool's own
// keys, which never replace these. An anonymous caller gets 200 with every
// permission false. A failed GitHub membership check returns 503.
func (c *Client) StatusHandler(fields []StatusField, extra func(*http.Request) map[string]any) http.Handler {
	permissions := make([]string, len(fields))
	for i, field := range fields {
		permissions[i] = field.Permission
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		session, err := c.Lookup(r.Context(), r.Header.Get("Cookie"), permissions...)
		if err != nil {
			c.unavailable(w, r, "", err)
			return
		}
		body := map[string]any{}
		if extra != nil {
			for key, value := range extra(r) {
				body[key] = value
			}
		}
		// operator is reserved even when no one is signed in: an extra key
		// must never make an anonymous caller look signed in.
		delete(body, "operator")
		if session.Operator != nil {
			body["operator"] = session.Operator
		}
		held := make(map[string]bool, len(fields))
		for _, field := range fields {
			body[field.Field] = session.Can(field.Permission)
			held[field.Permission] = session.Can(field.Permission)
		}
		body["permissions"] = held
		encoded, err := json.Marshal(body)
		if err != nil {
			httplog.SetError(r, err)
			http.Error(w, http.StatusText(http.StatusInternalServerError), http.StatusInternalServerError)
			return
		}
		writeBody(w, http.StatusOK, encoded)
	})
}

// SessionFrom returns the session Require let through.
func SessionFrom(r *http.Request) (Session, bool) {
	session, ok := r.Context().Value(sessionKey{}).(Session)
	return session, ok
}

// OperatorFrom returns the operator Require let through, or nil on a request
// that did not pass Require.
func OperatorFrom(r *http.Request) *Operator {
	session, _ := SessionFrom(r)
	return session.Operator
}

// unavailable answers 503 when authorization could not be checked, and logs on
// stdout and as an Error event: the response alone does not say why.
func (c *Client) unavailable(w http.ResponseWriter, r *http.Request, permission string, err error) {
	message := strings.ReplaceAll(err.Error(), "\r", "")
	message = strings.ReplaceAll(message, "\n", " ")
	log.Printf("authorization check for %q failed: %q", c.appID, message)
	payload := map[string]any{"error": err.Error()}
	if permission != "" {
		payload["permission"] = permission
	}
	c.events.LogAsync(logclient.Error, "Authorization service unavailable", payload)
	c.refuse(w, r, refusal{http.StatusServiceUnavailable, "authorization service unavailable", permission, err})
}

func (c *Client) refuse(w http.ResponseWriter, r *http.Request, denial refusal) {
	httplog.SetError(r, denial.Err)
	writeJSONError(w, denial)
}

// writeJSONError is the default refusal body, {"error": message}, plus the
// permission a signed-in caller lacks.
func writeJSONError(w http.ResponseWriter, denial refusal) {
	body := map[string]string{"error": denial.Message}
	if errors.Is(denial.Err, ErrForbidden) {
		body["permission"] = denial.Permission
	}
	encoded, err := json.Marshal(body)
	if err != nil {
		http.Error(w, http.StatusText(http.StatusInternalServerError), http.StatusInternalServerError)
		return
	}
	writeBody(w, denial.Status, encoded)
}

func writeBody(w http.ResponseWriter, status int, body []byte) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_, _ = w.Write(body)
}

func mutating(method string) bool {
	switch method {
	case http.MethodGet, http.MethodHead, http.MethodOptions:
		return false
	default:
		return true
	}
}
