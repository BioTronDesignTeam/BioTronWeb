package tools

import (
	"context"
	"encoding/json"
	"errors"

	"github.com/BioTronDesignTeam/BioTronWeb/apps/sprinter/backend/internal/model"
)

// WhoHasAccess describes policy, without a second user/grant database or roster.
type WhoHasAccess struct{}

func (WhoHasAccess) Privileged() bool { return true }
func (WhoHasAccess) Spec() model.ToolSpec {
	return model.ToolSpec{Name: "who_has_access", Description: "Explain the GitHub organization role required for exo-gui or sprinter. Does not list people or sessions.",
		Schema: json.RawMessage(`{"type":"object","properties":{"app":{"type":"string","enum":["exo-gui","sprinter"]}},"required":["app"]}`)}
}
func (WhoHasAccess) Run(_ context.Context, args json.RawMessage) (string, error) {
	var input struct {
		App string `json:"app"`
	}
	if err := decode(args, &input); err != nil {
		return "", err
	}
	switch input.App {
	case "exo-gui":
		return "Active BioTronDesignTeam members and owners can view Exo GUI. Only organization owners can send commands. GitHub is checked on every protected request.", nil
	case "sprinter":
		return "Only active BioTronDesignTeam organization owners can use the Sprinter admin application. Discord command guards remain configured separately.", nil
	default:
		return "", errors.New("app must be exo-gui or sprinter")
	}
}
