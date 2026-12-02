# Infrastructure

Each service directory keeps its Compose definition beside the image and
configuration it uses. The repository-root `docker-compose.yml` combines the
database and three applications. The public proxy and Infisical have independent
lifecycles.

| Directory / file | Purpose |
| --- | --- |
| `database/compose.yml` | Application Postgres and the role initialization job |
| `database/initialize-roles.sh` | Create/rotate Sprinter's restricted database login |
| `database/migration-runner/` | Prisma CLI image, command wrapper, and post-migration grants |
| `proxy/` | Nginx image, routing/security configuration, and Compose stack with cloudflared |
| `infisical/` | Independent secrets store and its setup/settings guide |
| `no-host-ports.yml` | Remove application/database host ports for named instances |
| `tests/` | Compose, proxy, database permissions, secret injection, and repository conventions |

Actual schemas and migration history belong to each app, currently
`apps/sprinter/prisma/`. The migration-runner directory contains tooling, not
the application's migration history. Database role initialization runs before
migrations; grants are reapplied afterward.

## Run

Authenticate and select your Infisical environment using
[the Infisical guide](infisical/README.md), then run from the repository root:

```bash
scripts/with-secrets stack scripts/launch infra
scripts/with-secrets stack scripts/launch web --build
scripts/with-secrets stack scripts/launch edge --no-tunnel --build
scripts/launch stop
```

Keep the tunnel closed locally. Named instances use
`scripts/with-secrets stack scripts/launch all --instance <name> --build`;
each retains its own network and database volume and publishes no host ports.
The proxy joins the instance networks selected by `EDGE_SITES` and routes each
hostname to the matching application. Its templates and includes live directly
under `proxy/`; `configure-sites.sh` is installed as a numbered Nginx entrypoint.

Only Sprinter uses the application database. Its API role can change data in
its own schema; migration commands use a separate owner URL. Create a migration
with `scripts/with-secrets sprinter infra/database/migration-runner/run.sh sprinter dev --name <name>`.
No merge publishes images, deploys services, or changes a host. Use
`scripts/launch` to select Compose files and create the required networks.

## Validate

```bash
mise run database   # disposable PostgreSQL, migration parity and live tests
mise run runtime    # image pins, Compose, proxy, permissions and configuration tests
mise run check      # all checks used by CI
```

Tests use disposable containers, networks and fixture credentials. They never
connect to deployed databases or fetch a real Infisical environment. Keep
database and Infisical backups before upgrades; never remove persistent volumes
as part of routine image updates. See `infisical/README.md` for the independent
store's bootstrap and recovery instructions.
