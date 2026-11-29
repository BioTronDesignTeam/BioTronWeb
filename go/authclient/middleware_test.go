package authclient

import (
	"bytes"
	"errors"
	"log"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestUnavailableEscapesLogEntries(t *testing.T) {
	var output bytes.Buffer
	previous := log.Writer()
	log.SetOutput(&output)
	t.Cleanup(func() { log.SetOutput(previous) })
	c := New("exo-gui")
	w := httptest.NewRecorder()
	c.unavailable(w, httptest.NewRequest(http.MethodGet, "/v1/auth/status", nil), "",
		errors.New("upstream failure\r\nforged log entry\x1b[2J"))
	if w.Code != http.StatusServiceUnavailable {
		t.Fatalf("status = %d", w.Code)
	}
	got := output.String()
	if strings.Count(got, "\n") != 1 || strings.ContainsAny(got, "\r\x1b") ||
		!strings.Contains(got, `"upstream failure forged log entry\x1b[2J"`) {
		t.Fatalf("unescaped log entry: %q", got)
	}
}
