# Infisical

Infisical is the only supported source for application and edge settings, locally
and on hosts. The CLI injects values into the child process; nothing exports
secrets to a dotenv file. No application dotenv file is read by launch, Go or Vite.
Tests use isolated process fixtures and never authenticate to a real project.

## Setup

Run `mise install` to install the pinned Infisical CLI. Create a project and a
separate environment for local development, staging and production. Grant each
developer or machine identity access only to its intended environment. Configure
these non-secret selectors in your shell:

`INFISICAL_API_URL` is the explicit server URL (including your private HTTPS URL
for self-hosting), `INFISICAL_PROJECT_ID` is the project UUID, and
`INFISICAL_ENVIRONMENT` is the exact environment slug. Optional
`INFISICAL_SECRET_PATH` defaults to `/`; linked imports are included.

Authenticate using `infisical login --domain "$INFISICAL_API_URL"`, or obtain
an environment-scoped machine identity access token and supply `INFISICAL_TOKEN`
through your host credential manager. Do not paste credentials into commands,
commit them, or run secret-bearing commands under shell tracing. The wrapper
removes the CLI access token before executing the app command. An authentication
or fetch failure stops startup; there is no file or offline fallback.

`scripts/with-secrets stack scripts/launch all --build` starts the Compose stack.
`mise run dev` runs that command. Use `--instance staging` for an isolated named
instance. Keep `--no-tunnel` for local edge testing. Stop/status commands do not
need Infisical access, so they remain usable during a secrets-store outage.

For native development, first build the shared UI with
`npm run build -w packages/style`, then use one app's scope:

`scripts/with-secrets biotron npm run dev -w apps/biotron/frontend`

`scripts/with-secrets exogui bash -c 'cd apps/exogui/backend && go run .'`

An app scope maps only its `APP_*` names to native unprefixed names. Stack scope
keeps names prefixed for Compose; never flatten several apps' settings together.
The native Sprinter database URL must address loopback PostgreSQL; the Compose
URL uses its internal `postgres` alias. Use distinct environment/folder settings
for native and Compose workflows. Store `SPRINTER_DISCORD_ENABLED` as written.
Native migrations prefer `SPRINTER_MIGRATE_DATABASE_URL` over the app-role URL;
keep owner credentials restricted to an identity used for migration operations.
Use separate signing keys and GitHub Apps for the two gated apps. Local HTTP URLs
need an explicitly false app-prefixed COOKIE_SECURE; HTTPS uses true. GitHub App
credentials and callback registration are described in
[the auth guide](../../go/authclient/README.md).

## Settings catalogue

The following are Infisical key names. Empty optional entries may be omitted.
Defaults remain in code/Compose; this table is documentation, not a credentials
file. URLs and VITE keys are public configuration; all VITE values enter the
browser bundle. Change them only with a rebuild. Never store a secret in VITE.
Application database URLs and all keys/tokens/passwords stay server-side.

### Biotron

| Infisical key | Default / setup |
| --- | --- |
| `BIOTRON_WEB_PORT` | `5173` |
| `BIOTRON_VITE_SITE_URL` | `http://localhost:5173` |
| `BIOTRON_VITE_GOOGLE_SITE_VERIFICATION` | Optional; unset. |
| `BIOTRON_VITE_GOOGLE_CALENDAR_ID` | Optional; unset. |

### ExoGUI

| Infisical key | Default / setup |
| --- | --- |
| `EXOGUI_VITE_API_URL` | `http://localhost:8081` |
| `EXOGUI_PORT` | `8081` |
| `EXOGUI_FRONTEND_URL` | `http://localhost:5174` |
| `EXOGUI_LOG_LEVEL` | `info` |
| `EXOGUI_GRAFANA_OTLP_ENDPOINT` | Optional; unset. |
| `EXOGUI_GRAFANA_OTLP_USER` | Optional; unset. |
| `EXOGUI_GRAFANA_OTLP_TOKEN` | Optional; unset. |
| `EXOGUI_POSTHOG_HOST` | Optional; unset. |
| `EXOGUI_POSTHOG_API_KEY` | Optional; unset. |
| `EXOGUI_BIOTRON_ENV` | Optional; unset. |
| `EXOGUI_API_PORT` | `8081` |
| `EXOGUI_WEB_PORT` | `5174` |
| `EXOGUI_GITHUB_ORG` | `BioTronDesignTeam` |
| `EXOGUI_GITHUB_APP_ID` | Required for GitHub sign-in. |
| `EXOGUI_GITHUB_APP_CLIENT_ID` | Required for GitHub sign-in. |
| `EXOGUI_GITHUB_APP_CLIENT_SECRET` | Required for GitHub sign-in. |
| `EXOGUI_GITHUB_APP_PRIVATE_KEY` | Required for GitHub sign-in. |
| `EXOGUI_SESSION_SIGNING_KEY` | Required for GitHub sign-in. |
| `EXOGUI_COOKIE_SECURE` | `true`; set false only for explicit HTTP loopback development. |
| `EXOGUI_OAUTH_CALLBACK_URL` | `http://localhost:8081/auth/github/callback` |

### Sprinter

| Infisical key | Default / setup |
| --- | --- |
| `SPRINTER_VITE_API_URL` | `http://localhost:8082` |
| `SPRINTER_DISCORD_ENABLED` | `false` |
| `SPRINTER_DISCORD_TOKEN` | Optional; unset. |
| `SPRINTER_DISCORD_GUILD_ID` | Optional; unset. |
| `SPRINTER_GEMINI_API_KEY` | Optional; unset. |
| `SPRINTER_GEMINI_MODEL` | `gemini-2.5-flash` |
| `SPRINTER_THREAD_MAX_TURNS` | `40` |
| `SPRINTER_AGENT_TIMEOUT` | `2m` |
| `SPRINTER_POLL_INTERVAL` | `5m` |
| `SPRINTER_LOG_LEVEL` | `info` |
| `SPRINTER_GRAFANA_OTLP_ENDPOINT` | Optional; unset. |
| `SPRINTER_GRAFANA_OTLP_USER` | Optional; unset. |
| `SPRINTER_GRAFANA_OTLP_TOKEN` | Optional; unset. |
| `SPRINTER_POSTHOG_HOST` | Optional; unset. |
| `SPRINTER_POSTHOG_API_KEY` | Optional; unset. |
| `SPRINTER_BIOTRON_ENV` | Optional; unset. |
| `SPRINTER_PORT` | `8082` |
| `SPRINTER_FRONTEND_URL` | `http://localhost:5175` |
| `SPRINTER_CORS_ORIGINS` | `http://127.0.0.1:5175` |
| `SPRINTER_DATABASE_URL` | Set the app-role URL; use a separate owner URL for migrations. Include `?schema=sprinter`. |
| `SPRINTER_MIGRATE_DATABASE_URL` | Set the app-role URL; use a separate owner URL for migrations. Include `?schema=sprinter`. |
| `SPRINTER_API_PORT` | `8082` |
| `SPRINTER_WEB_PORT` | `5175` |
| `SPRINTER_GITHUB_ORG` | `BioTronDesignTeam` |
| `SPRINTER_GITHUB_APP_ID` | Required for GitHub sign-in. |
| `SPRINTER_GITHUB_APP_CLIENT_ID` | Required for GitHub sign-in. |
| `SPRINTER_GITHUB_APP_CLIENT_SECRET` | Required for GitHub sign-in. |
| `SPRINTER_GITHUB_APP_PRIVATE_KEY` | Required for GitHub sign-in. |
| `SPRINTER_SESSION_SIGNING_KEY` | Required for GitHub sign-in. |
| `SPRINTER_COOKIE_SECURE` | `true`; set false only for explicit HTTP loopback development. |
| `SPRINTER_OAUTH_CALLBACK_URL` | `http://localhost:8082/auth/github/callback` |
| `SPRINTER_GOOGLE_CALENDAR_ID` | Optional; unset. |
| `SPRINTER_GOOGLE_CALENDAR_API_KEY` | Optional; unset. |

### PostgreSQL

| Infisical key | Default / setup |
| --- | --- |
| `POSTGRES_USER` | `biotron` |
| `POSTGRES_PASSWORD` | Required; unique per environment. |
| `POSTGRES_DB` | `biotron` |
| `POSTGRES_PORT` | `5432` |
| `SPRINTER_DB_PASSWORD` | Required; unique per environment. |

### Edge

| Infisical key | Default / setup |
| --- | --- |
| `EDGE_SITES` | `local=localhost` |
| `CLOUDFLARE_TUNNEL_TOKEN` | Optional; unset. |

Set `EDGE_SUBNET` only if the default `10.213.255.0/29` is already taken.
The edge reads its tunnel token from an environment-backed Compose secret, not
from an env file. Never open the tunnel on a development machine.

## Self-hosting bootstrap exception

Infisical cannot retrieve its own startup keys from itself. Only this independent
store uses an external root-owned `0600` bootstrap file at
`/etc/biotron/infisical.env` (override with `INFISICAL_BOOTSTRAP_FILE`). There is
no bootstrap template in Git. Provision these keys with your host credential
manager: `ENCRYPTION_KEY` (generate with `openssl rand -hex 16`), `AUTH_SECRET`
(`openssl rand -base64 32`), and `INFISICAL_DB_PASSWORD`
(`openssl rand -hex 32`, URI-safe). Do not regenerate existing keys.
Optional public settings are `INFISICAL_SITE_URL` (default
`http://localhost:8090`) and `INFISICAL_PORT` (8090).

`sudo scripts/launch secrets` starts the independent store. It binds only to
loopback and shares no network or database volume with the applications.
Use a private SSH forward or private HTTPS ingress for administration, and
create the administrator before granting anyone else access. Configure the CLI
against that server before starting application services. The normal stack's
`all` and `stop` targets never touch Infisical.

## Updates and backups

Editing Infisical does not update existing containers. Re-run the wrapper and
launch to recreate containers with changed runtime values; rebuild for VITE
changes. Docker administrators can inspect container environments.

Back up Infisical's Postgres data and bootstrap keys separately with restrictive
permissions and encryption. Test restoration against the same pinned image and
encryption key. Never delete `biotron-secrets_postgres-data`, use `down -v`,
or regenerate encryption keys as routine cleanup. The Redis volume holds queues
and cache. The pinned `INFISICAL_IMAGE` default lives in Compose; upgrade it
deliberately after release review and a backup.

Official references: [CLI](https://infisical.com/docs/cli/usage) and
[self-hosting](https://infisical.com/docs/self-hosting/deployment-options/docker-compose).
