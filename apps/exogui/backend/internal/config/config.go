package config

import (
	"os"
)

// Config is the backend's runtime configuration, sourced from environment
// variables. See ../.env.example for the full list.
type Config struct {
	Port        string
	FrontendURL string
}

func Load() Config {
	return Config{
		Port:        getenv("PORT", "8081"),
		FrontendURL: getenv("FRONTEND_URL", "http://localhost:5174"),
	}
}

func getenv(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}
