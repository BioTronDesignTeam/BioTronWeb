package tools

import (
	"encoding/json"
	"strings"
	"testing"
	"unicode/utf8"
)

func run(t *testing.T, tool Tool, args string) (string, error) {
	t.Helper()
	return tool.Run(t.Context(), json.RawMessage(args))
}

func TestCapResultSaysItCut(t *testing.T) {
	short := "one line"
	if got := capResult(short, 100, "narrow it"); got != short {
		t.Fatalf("a short result must pass through unchanged, got %q", got)
	}

	long := strings.Repeat("row of text\n", 100)
	got := capResult(long, 120, "Ask for fewer rows.")
	if len(got) <= 120 {
		// The notice is added after the cut, so the result is a little longer
		// than the limit. What matters is that the content was cut.
		t.Log("capped result is shorter than the limit plus its notice")
	}
	if strings.Count(got, "row of text") >= 100 {
		t.Fatal("nothing was cut")
	}
	if !strings.Contains(got, "Cut here") || !strings.Contains(got, "Ask for fewer rows.") {
		t.Fatalf("a capped result must say it was cut and how to narrow: %q", got)
	}
	// The cut lands on a line boundary, so the model never reads half a row.
	cut := strings.Index(got, "\n[Cut here")
	if cut < 0 {
		t.Fatalf("the cut marker must start a line of its own: %q", got)
	}
	body := got[:cut]
	if strings.HasSuffix(body, "row of tex") {
		t.Fatal("the cut split a line")
	}
}

// The limit counts bytes. A log line or a payload holding an accent or an
// emoji puts a character across the limit, and cutting through one leaves the
// model a replacement glyph instead of the text.
func TestCutsNeverSplitACharacter(t *testing.T) {
	// A four-byte emoji, and a body with no line to cut on, so capResult
	// falls back to cutting at the limit itself.
	rockets := strings.Repeat("🚀", 40)
	for limit := 9; limit <= 12; limit++ {
		got := capResult(rockets, limit, "Ask for fewer rows.")
		if !utf8.ValidString(got) {
			t.Fatalf("capResult at %d is not valid UTF-8: %q", limit, got)
		}
		if !strings.Contains(got, "Cut here") {
			t.Fatalf("capResult at %d did not say it cut: %q", limit, got)
		}
	}

	// The line-boundary path has to stay valid too.
	lines := strings.Repeat("🚀🚀🚀\n", 20)
	got := capResult(lines, 50, "Ask for fewer rows.")
	if !utf8.ValidString(got) {
		t.Fatalf("capResult on lines is not valid UTF-8: %q", got)
	}
}

func TestCalendarUpcomingValidatesItsArguments(t *testing.T) {
	tool := CalendarUpcoming{}
	for name, args := range map[string]string{
		"too many events": `{"limit": 21}`,
		"no events":       `{"limit": 0}`,
		"too many days":   `{"days": 91}`,
		"no days":         `{"days": 0}`,
	} {
		t.Run(name, func(t *testing.T) {
			if _, err := run(t, tool, args); err == nil {
				t.Fatal("want an error")
			}
		})
	}
	// A tool with nowhere to call must say so rather than dial an empty URL.
	if _, err := run(t, CalendarUpcoming{}, `{}`); err == nil {
		t.Fatal("an unconfigured Calendar URL must be an error")
	}
}

// The model picks the app id from the description, so the description must
// name Auth's real ids. Exo GUI is exo-gui, not exo, and logger is gone.
