package tools

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"time"

	"github.com/BioTronDesignTeam/BioTronWeb/apps/sprinter/backend/internal/calendar"
	"github.com/BioTronDesignTeam/BioTronWeb/apps/sprinter/backend/internal/model"
)

const calendarCap = 4000

// CalendarUpcoming reads Calendar's public "what is on next" endpoint. Which
// occurrences count as upcoming is Calendar's rule, decided there once; this
// tool asks the question rather than reimplementing the answer.
type CalendarUpcoming struct {
	Client *calendar.Client
}

type calendarArgs struct {
	Limit *int `json:"limit"`
	Days  *int `json:"days"`
}

func (t CalendarUpcoming) Spec() model.ToolSpec {
	return model.ToolSpec{
		Name: "calendar_upcoming",
		Description: "Events that are still to come or still running, soonest " +
			"first, from the BioTron team calendar. Each event has a title, the " +
			"calendar it belongs to, a start, an end, a location and a link. " +
			"Returns at most 20 events and " + fmt.Sprint(calendarCap) + " characters.",
		Schema: json.RawMessage(`{
			"type": "object",
			"properties": {
				"limit": {"type": "integer", "description": "How many events, 1 to 20. Defaults to 5."},
				"days": {"type": "integer", "description": "How far ahead to look, 1 to 90 days. Defaults to 42."}
			}
		}`),
	}
}

func (t CalendarUpcoming) Run(ctx context.Context, args json.RawMessage) (string, error) {
	var parsed calendarArgs
	if err := decode(args, &parsed); err != nil {
		return "", err
	}
	limit, err := clampInt(parsed.Limit, 5, 20)
	if err != nil {
		return "", fmt.Errorf("limit %w", err)
	}
	days, err := clampInt(parsed.Days, 42, 90)
	if err != nil {
		return "", fmt.Errorf("days %w", err)
	}

	if t.Client == nil {
		return "", errors.New("google calendar is not configured")
	}
	now := time.Now()
	occurrences, err := t.Client.Occurrences(ctx, "", now, now.AddDate(0, 0, days))
	if err != nil {
		return "", err
	}
	if len(occurrences) > limit {
		occurrences = occurrences[:limit]
	}
	var out strings.Builder
	fmt.Fprintf(&out, "%d events in the next %d days, soonest first.\n", len(occurrences), days)
	for _, event := range occurrences {
		fmt.Fprintf(&out, "- %s | calendar: %s | starts: %s | ends: %s",
			event.Title, fallback(event.ScopePath, "unknown"),
			stamp(event.StartsAt), stamp(event.EndsAt))
		if event.AllDay {
			out.WriteString(" | all day")
		}
		if event.Location != "" {
			fmt.Fprintf(&out, " | location: %s", event.Location)
		}
		if event.URL != "" {
			fmt.Fprintf(&out, " | url: %s", event.URL)
		}
		out.WriteString("\n")
	}
	return capResult(strings.TrimRight(out.String(), "\n"), calendarCap,
		"Ask for fewer events or a shorter window."), nil
}

func fallback(value, whenEmpty string) string {
	if strings.TrimSpace(value) == "" {
		return whenEmpty
	}
	return value
}
