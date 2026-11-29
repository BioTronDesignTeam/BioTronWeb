package calendar

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"time"
)

// TeamScopeID is the stable local identifier of the external team calendar.
// It is not Google's calendar ID and preserves Sprinter's UUID schema.
const TeamScopeID = "00000000-0000-4000-8000-000000000001"

// NewGoogleClient reads one public Google Calendar. The API key stays in the
// backend; the public website needs only the calendar ID for its embed.
func NewGoogleClient(calendarID, apiKey string, location *time.Location) *Client {
	c := NewClient("https://www.googleapis.com/calendar/v3", location)
	c.google = true
	c.googleID, c.googleKey = calendarID, apiKey
	return c
}

type googleTime struct{ DateTime, Date, TimeZone string }
type googleEvent struct {
	ID, Status, Summary, Description, Location, HTMLLink string
	Sequence                                             int
	Start, End, OriginalStartTime                        googleTime
}

func (c *Client) googleRequest(ctx context.Context, path string, query url.Values, out any) (int, error) {
	if c.googleID == "" || c.googleKey == "" {
		return 0, errors.New("google calendar is not configured")
	}
	ctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet,
		c.baseURL+"/calendars/"+url.PathEscape(c.googleID)+"/events"+path+"?"+query.Encode(), nil)
	if err != nil {
		return 0, errors.New("invalid Google Calendar request")
	}
	req.Header.Set("X-Goog-Api-Key", c.googleKey)
	resp, err := c.http.Do(req)
	if err != nil {
		return 0, errors.New("google calendar request failed")
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return resp.StatusCode, nil
	}
	if err := json.NewDecoder(io.LimitReader(resp.Body, 8<<20)).Decode(out); err != nil {
		return 0, errors.New("invalid Google Calendar response")
	}
	return resp.StatusCode, nil
}

func (c *Client) googleOccurrences(ctx context.Context, scope string, from, to time.Time) ([]Occurrence, error) {
	if scope != "" && scope != TeamScopeID {
		return nil, errors.New("select the Google team calendar for this automation")
	}
	query := url.Values{"timeMin": {from.UTC().Format(time.RFC3339)}, "timeMax": {to.UTC().Format(time.RFC3339)},
		"singleEvents": {"true"}, "showDeleted": {"false"}, "orderBy": {"startTime"}, "maxResults": {"2500"}}
	var result []Occurrence
	for range 20 {
		var response struct {
			Items         []googleEvent
			NextPageToken string
		}
		status, err := c.googleRequest(ctx, "", query, &response)
		if err != nil {
			return nil, err
		}
		if status != http.StatusOK {
			return nil, fmt.Errorf("google calendar returned HTTP %d", status)
		}
		for _, event := range response.Items {
			if event.Status == "cancelled" {
				continue
			}
			occ, err := c.occurrence(event)
			if err != nil {
				return nil, err
			}
			result = append(result, occ)
		}
		if response.NextPageToken == "" {
			return within(result, from, to), nil
		}
		query.Set("pageToken", response.NextPageToken)
	}
	return nil, errors.New("google calendar exceeded the pagination limit")
}

func (c *Client) eventTime(value googleTime) (time.Time, error) {
	if value.DateTime != "" {
		return time.Parse(time.RFC3339, value.DateTime)
	}
	return time.ParseInLocation(localDateLayout, value.Date, c.location)
}

func (c *Client) occurrence(event googleEvent) (Occurrence, error) {
	start, err := c.eventTime(event.Start)
	if err != nil {
		return Occurrence{}, errors.New("google calendar event has invalid start")
	}
	end, err := c.eventTime(event.End)
	if err != nil || event.ID == "" || !end.After(start) {
		return Occurrence{}, errors.New("google calendar event has invalid end or identity")
	}
	original := start
	if event.OriginalStartTime.Date != "" || event.OriginalStartTime.DateTime != "" {
		original, err = c.eventTime(event.OriginalStartTime)
		if err != nil {
			return Occurrence{}, errors.New("google calendar recurrence has invalid original start")
		}
	}
	return Occurrence{UID: event.ID, RecurrenceID: original.In(c.location).Format("2006-01-02T15:04:05"),
		SeriesSequence: event.Sequence, Title: event.Summary, Description: event.Description,
		Location: event.Location, URL: event.HTMLLink, StartsAt: start, EndsAt: end,
		AllDay: event.Start.Date != "", Timezone: c.location.String(), ScopeID: TeamScopeID, ScopePath: "Team"}, nil
}

// Lookup distinguishes cancellation/deletion from a moved event. Transport or
// permission failures remain errors, never evidence that an event was cancelled.
func (f *Feed) Lookup(ctx context.Context, uid, recurrence string) (Status, error) {
	if f.google == nil {
		return f.Status(uid, recurrence), nil
	}
	var event googleEvent
	status, err := f.google.googleRequest(ctx, "/"+url.PathEscape(uid), url.Values{}, &event)
	if err != nil {
		return StatusExists, err
	}
	if status == http.StatusNotFound || status == http.StatusGone {
		return StatusDeleted, nil
	}
	if status != http.StatusOK {
		return StatusExists, fmt.Errorf("google calendar returned HTTP %d", status)
	}
	if event.Status == "cancelled" {
		return StatusCancelled, nil
	}
	if event.ID != uid || event.Status != "confirmed" && event.Status != "tentative" {
		return StatusExists, errors.New("invalid Google Calendar event status")
	}
	return StatusExists, nil
}
