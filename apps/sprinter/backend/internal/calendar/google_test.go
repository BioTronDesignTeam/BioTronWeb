package calendar

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestGooglePaginationRecurrencesAndAllDay(t *testing.T) {
	calls := 0
	api := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls++
		if r.Header.Get("X-Goog-Api-Key") != "fixture" || r.URL.Query().Get("key") != "" {
			t.Error("API key missing from header or exposed in URL")
		}
		if r.URL.Query().Get("singleEvents") != "true" || r.URL.Query().Get("timeMin") == "" {
			t.Error("recurrence expansion/window missing")
		}
		if r.URL.Query().Get("pageToken") == "" {
			_, _ = w.Write([]byte(`{"items":[{"id":"recurring-instance","status":"confirmed","sequence":4,"summary":"Meeting","start":{"dateTime":"2026-11-29T12:00:00-05:00"},"end":{"dateTime":"2026-11-29T13:00:00-05:00"},"originalStartTime":{"dateTime":"2026-11-29T10:00:00-05:00"}}],"nextPageToken":"second"}`))
		} else {
			_, _ = w.Write([]byte(`{"items":[{"id":"all-day","status":"confirmed","summary":"Workshop","start":{"date":"2026-11-30"},"end":{"date":"2026-12-01"}},{"id":"cancelled","status":"cancelled"}]}`))
		}
	}))
	defer api.Close()
	location, err := time.LoadLocation("America/Toronto")
	if err != nil {
		t.Fatal(err)
	}
	c := NewGoogleClient("team@example.test", "fixture", location)
	c.baseURL = api.URL
	from := time.Date(2026, 11, 28, 0, 0, 0, 0, time.UTC)
	items, err := c.Occurrences(context.Background(), TeamScopeID, from, from.AddDate(0, 0, 5))
	if err != nil || len(items) != 2 || calls != 2 {
		t.Fatalf("items=%+v calls=%d err=%v", items, calls, err)
	}
	if items[0].UID != "recurring-instance" || items[0].RecurrenceID != "2026-11-29T10:00:00" || items[0].Sequence() != 4 {
		t.Fatalf("incorrect recurrence identity: %+v", items[0])
	}
	if !items[1].AllDay || items[1].StartsAt.In(location).Hour() != 0 {
		t.Fatalf("all-day event changed date: %+v", items[1])
	}
	if _, err := c.Occurrences(context.Background(), "retired-scope", from, from.Add(time.Hour)); err == nil {
		t.Fatal("old scope silently mapped to Google calendar")
	}
}

func TestGoogleCancellationLookupNeverConfusesAnOutageWithDeletion(t *testing.T) {
	for _, test := range []struct {
		status int
		body   string
		want   Status
		fail   bool
	}{
		{http.StatusOK, `{"id":"event","status":"confirmed"}`, StatusExists, false},
		{http.StatusOK, `{"id":"event","status":"cancelled"}`, StatusCancelled, false},
		{http.StatusNotFound, ``, StatusDeleted, false},
		{http.StatusForbidden, ``, StatusExists, true},
		{http.StatusTooManyRequests, ``, StatusExists, true},
		{http.StatusOK, `{`, StatusExists, true},
		{http.StatusOK, `{}`, StatusExists, true},
	} {
		api := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
			w.WriteHeader(test.status)
			_, _ = w.Write([]byte(test.body))
		}))
		c := NewGoogleClient("team", "fixture", time.UTC)
		c.baseURL = api.URL
		feed, err := c.Feed(context.Background())
		if err != nil {
			t.Fatal(err)
		}
		status, err := feed.Lookup(context.Background(), "event", "")
		api.Close()
		if status != test.want || (err != nil) != test.fail {
			t.Fatalf("HTTP%d body=%q: status=%v err=%v", test.status, test.body, status, err)
		}
	}
}

func TestGoogleUnconfiguredAndPartialPagesFailClosed(t *testing.T) {
	c := NewGoogleClient("", "", time.UTC)
	if _, err := c.Occurrences(context.Background(), "", time.Now(), time.Now().Add(time.Hour)); err == nil {
		t.Fatal("unconfigured source looks empty")
	}
	api := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Query().Get("pageToken") == "" {
			_, _ = w.Write([]byte(`{"items":[],"nextPageToken":"next"}`))
			return
		}
		w.WriteHeader(http.StatusServiceUnavailable)
	}))
	defer api.Close()
	c = NewGoogleClient("team", "fixture", time.UTC)
	c.baseURL = api.URL
	if items, err := c.Occurrences(context.Background(), "", time.Now(), time.Now().Add(time.Hour)); err == nil || len(items) != 0 {
		t.Fatal("partial fetch interpreted as a complete calendar")
	}
	if strings.Contains(c.baseURL, "fixture") {
		t.Fatal("key leaked into endpoint")
	}
}
