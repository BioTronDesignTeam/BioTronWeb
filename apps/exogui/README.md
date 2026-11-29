# Exo

Exo is the operator UI and the telemetry API for the exoskeleton. Today the
API serves `/health`, `/v1/auth/status`, and the gated prefixes. The live, historical, and
command routes are a plan, not code. The machine list in the UI is a
placeholder. The hardware side, an STM32 that reads the sensors and an ESP32
that posts telemetry, is not in this repository.

This app was the `exo-gui` repository. `exo-gui` is still its app id in Auth.
Its Compose project is `biotron-exogui`, and it reports its events as
`exogui-api`. The code is MIT licensed; see `LICENSE`.

## Layout

| Path | What |
|------|------|
| `backend/` | Go `net/http` API. `/health` and the permission gate. No database code yet. |
| `frontend/` | Vite and React UI, served by Nginx. |
| `docker-compose.yml` | `exogui-api` and `exogui-web` on the `biotron` network. |
| `.env.example` | Every variable the app reads. Copy it to `.env`. |

## Run

Configure this app's GitHub credentials as described in
[the shared auth guide](../../go/authclient/README.md), then run `./launch web
--no-sprinter --build` from the root. ExoGUI needs no database. For Vite/Go
development, start the frontend and backend independently using the commands below.

## Develop

Open the monorepo in its devcontainer. It supplies Node 24 and Go 1.27, and
its post-create step installs the workspaces. Then:

```bash
npm run dev -w apps/exogui/frontend          # http://localhost:5174
cd apps/exogui/backend && PORT=8081 go run . # http://localhost:8081, reads ../.env
npm run lint                                 # Oxlint, from the root
```

The backend defaults to port 8080, which Auth uses, so pass `PORT=8081`.

## Environment

One file, `apps/exogui/.env`, feeds Compose, the backend, and the frontend. Do not add environment files below it. The backend reads `PORT`,
`backend/internal/config`. The shared `go/logclient` reads `LOG_LEVEL`
and the optional Grafana and PostHog variables listed in
`go/logclient/README.md`.

- `FRONTEND_URL` is the one CORS origin.
  instance network; an empty value means the default too. When Auth is
  unreachable, every gated route answers `503`.

`VITE_API_URL` and `VITE_AUTH_URL` are compiled into the frontend bundle;
Compose passes them to `exogui-web` as build arguments. A production build fails
if either is unset. Nothing in the UI calls the API yet.

## Authorization

ExoGUI owns its sign-in callback and session through `go/authclient`. Active
GitHub organization members and owners may read live/historical routes;
only owners may use `/v1/commands/`. The backend checks the current role on
every request and fails closed on GitHub errors. There are no guest keys or
custom grants. See [authentication setup](../../go/authclient/README.md).

## Backend

Go's standard `net/http`, with no framework. Exo issues no sessions; Auth
does. CORS allows `FRONTEND_URL` only, with `GET`, `POST`, and `OPTIONS`.
`GET /health` answers `{"status":"ok"}` to anyone. Routes match exactly: `/health/` and `/HEALTH` are `404`.

Exo reports to Grafana and PostHog as `exogui-api`. `/health` is never sent.

| Message | Level | Payload |
|---|---|---|
| Exo API started | Info | `port` |
| HTTP request completed | Info; Warning on 4xx; Error on 5xx | `method`, `path`, `status`, `duration_ms`, `actor` once the gate let them through, and `error` when it failed |
| Authorization service unavailable | Error | `permission`, `error` |
| Exo API stopping | Info | |
| Exo API failed | Error | `error`: the listener could not open or stopped serving; the process then exits non-zero and Docker restarts it |

Every path out of the process flushes the queued events first, a failed
listener included.

## Frontend

The shared SessionProvider calls this app's own `/v1/auth/status`; sign-in and
sign-out use its API too. `VITE_API_URL` is `/api` in deployment and defaults
to `http://localhost:8081` locally. Session cookies are host-only; the frontend
never handles GitHub tokens or private keys. The public site has no session.

## Database

Exo has none yet. Its Prisma schema held only a local copy of Auth's
tables, which a later migration dropped, so the `exo-migrate` image and
`DATABASE_URL` went too. A deployment migrated before then keeps an empty
`exo` schema with Prisma's `_prisma_migrations` table; it is harmless, and
`DROP SCHEMA exo CASCADE` removes it. The telemetry tables bring back a
schema and a migrate service when ingest lands.

## Telemetry wire shape

The planned ingest takes one POST per batch from one machine. Nothing serves
it yet. A batch is a `machine_id` and its samples, about 10 ms apart. Each
sample has a microsecond `sampled_at`, a per-run `seq`, the battery, both
legs, and two status strings:

```json
{
  "machine_id": "exo-001",
  "samples": [
    {
      "sampled_at": 1767225600000000,
      "seq": 0,
      "battery": { "voltage": 48.1, "current": 3.0 },
      "left": { "temp": 41.0, "position": 1.2, "velocity": 0.0, "torque": 2.0, "error": 0 },
      "right": { "temp": 41.0, "position": 1.2, "velocity": 0.0, "torque": 2.0, "error": 0 },
      "mcu_status": "ok",
      "link_status": "ok"
    }
  ]
}
```
