# Infrastructure

Compose runs Postgres, the three apps, and optional independent edge/Infisical
stacks. `scripts/launch` selects the Compose files, uses Infisical-injected settings,
and creates the external networks. No CI job deploys or publishes these images.

| Path | Purpose |
| --- | --- |
| `docker-compose.yml` | Postgres and the idempotent Sprinter role initializer |
| `postgres/init/` | Application database role and grants |
| `migrate/` | Pinned Prisma CLI, migrations, and per-app grants |
| `edge/docker-compose.yml` | Nginx and optional cloudflared |
| `nginx/` | Edge routes/security headers and frontend domain substitution |
| `infisical/` | Independent secrets store with its own Postgres and Redis |
| `no-host-ports.yml` | Remove host ports for explicitly named instances |
| `tests/` | Compose, edge, database-role, CSP, and line-ending regression tests |

## Local use

Configure the Infisical CLI as described in [the secrets guide](infisical/README.md).
Store local and deployed settings there; no app or edge env files are read.

```bash
scripts/with-secrets stack scripts/launch infra
scripts/with-secrets stack scripts/launch web --build
scripts/with-secrets stack scripts/launch edge --no-tunnel --build   # only if testing edge routing
scripts/launch stop                     # preserve all database volumes
```

Local service ports bind to loopback only. Never open a public tunnel from a
development checkout. GitHub sign-in must be configured independently in ExoGUI
and Sprinter; see `go/authclient/README.md`. The public website needs no credentials.

## Explicit instances

`scripts/launch all --instance <name> --build` uses injected settings,
an independent Compose project `biotron-<name>`, network, and database volume.
Named instances publish no host ports. Supply app-prefixed database URLs, GitHub
credentials, signing keys, frontend/callback URLs, secure-cookie settings, and
public build configuration explicitly. The Infisical wrapper injects them; it does not derive credentials or URLs.
Never share networks, databases, or credentials between instances.

The edge project joins the networks selected by `EDGE_SITES` and reaches apps
through instance-qualified service aliases. Within each hostname `/` serves
the frontend and `/api/` the backend. `:noindex` on an EDGE_SITES entry keeps
that instance out of search engines. Frontend images substitute BASE_DOMAIN
through `nginx/frontend-domain.sh`; no browser bundle may contain a secret.

Cloudflare Tunnel is the only public ingress. Administer hosts through Tailscale;
do not expose SSH, Nginx, app, or Postgres ports publicly. The tunnel token is a
read-only Compose secret supplied through `CLOUDFLARE_TUNNEL_TOKEN`. The edge
keeps restrictive CSP, read-only filesystems, and explicit trusted proxy addresses.
Do not widen proxy trust or HSTS as unrelated work.

## Database

Only Sprinter requires Postgres. `sprinter_app` has data rights in its own schema,
without DDL, superuser, or temporary-table rights. Only migrations use the owner.
Set `POSTGRES_PASSWORD` and `SPRINTER_DB_PASSWORD`; `postgres-roles` initializes
or rotates the application login before `sprinter-migrate` applies migrations.
Schema changes and Prisma migrations must agree. The old Auth/Calendar schemas
are preserved until separately backed up and retired; updates never drop them.

Keep independent backups before changing a PostgreSQL major version or secrets
store version. Infisical upgrades are deliberate and outside Dependabot's scope;
see `infisical/README.md`. Never delete volumes as part of an image update.

## Checks

```bash
mise run runtime    # image pins, Compose, real edge and database-role checks
mise run database   # disposable PostgreSQL, migration parity, Sprinter live tests
mise run check      # all CI checks, also frontend/backend/security/hooks
```

Database checks create isolated fixture databases with random test passwords and
remove their containers at exit. Native hosts use a random loopback forwarded
port; agent containers use an isolated port in their own network namespace.
`scripts/check-prisma` requires an explicit disposable PostgreSQL URL when run
directly. No test connects to a deployed instance.
