// Package auth names ExoGUI permissions checked by go/authclient.
package auth

// AppID identifies ExoGUI's per-app sign-in configuration.
const AppID = "exo-gui"

// Members may view telemetry; only organization owners may send commands.
const (
	PermissionLive       = "live"
	PermissionHistorical = "historical"
	PermissionCommands   = "commands"
)
