# BioTron platform

Three applications share one repository and a component library.

| Path | Purpose | Local ports |
| --- | --- | --- |
| `apps/biotron` | Public website, including the Google Calendar page | 5177 |
| `apps/exogui` | Exoskeleton UI and Go API | 5174 / 8081 |
| `apps/sprinter` | Discord bot, scheduler, admin UI and Go API | 5178 / 8084 |
| `packages/style` | Shared UI, theme, and session components | |
| `go/authclient` | GitHub login and authorization inside each gated backend | |
| `go/logclient` | Optional Grafana/PostHog logging | |
| `infra` | Postgres, migrations, edge and Infisical | |

Auth and Calendar are retired. Google Calendar owns events. GitHub organization
membership owns permissions: active members can view ExoGUI; owners can also
send commands and administer Sprinter. Biotron is public. Each gated app has
its own session and login handlers; neither depends on a central Auth service.
The former Status app remains retired; status pages are hosted outside this repo.

## Development

`mise.toml` pins the native toolchain and defines the same tasks used by CI.
Use Bash on Linux/macOS, or WSL on Windows. Docker with Compose is still needed
for the app stack and disposable integration-test databases; no devcontainer is used.
Install Git, a C compiler/libc headers (Go race tests), and the PostgreSQL client.
Security scanning also needs binutils, cpio, and rpm2cpio. The Cursor bootstrap
installs these Linux prerequisites and a checksum-verified mise binary.

| Tool | Version |
| --- | --- |
| Node | 24.22.2 |
| Go | 1.27.4 |
| Prisma | 6.19.3 |

```bash
mise trust
mise install
mise run setup        # npm lockfiles and Lefthook installation
mise run check        # every CI check, including disposable database tests
```

Cursor agents use `.cursor/environment.json` and `.cursor/install.sh` to set up
that same toolchain. Other machines can use their normal mise installation.
`mise tasks` lists the individual frontend, backend, database, runtime, sqlc,
lint, and security tasks. Run `mise run install` after a lockfile change.
No task requires production credentials or opens a public tunnel.

Lefthook checks staged frontend formatting, Go formatting, workflows, shell
scripts, and Prisma schemas. Checks never modify files or restage changes.
Fix a finding, then stage the corrected file. `mise run hooks:check` applies
those hooks to the whole tree, as CI does. The full `mise run check` replaces
the former precheck script. To skip hooks once, use `LEFTHOOK=0 git commit`.

Copy each remaining app's `.env.example` to its optional untracked `.env` for
local development. GitHub credentials must be configured before starting the
ExoGUI or Sprinter backend: see [the authentication setup](go/authclient/README.md).
Secrets belong in Infisical for deployment; local secrets/artifacts stay in the
project-level `../local/` directory, outside all worktrees.

```bash
./scripts/launch infra                 # Postgres and the Sprinter role
./scripts/launch web --build           # the three apps
./scripts/launch web --no-sprinter     # omit an app
./scripts/launch edge --no-tunnel      # local edge; never open a public tunnel locally
./scripts/launch stop                 # keep all data
```

Sprinter is the only app requiring Postgres. Discord stays off unless
`SPRINTER_DISCORD_ENABLED=true`. Its Discord command guards are separate from
the GitHub-owner gate on its web administration.

## Google Calendar

Create a team calendar in Google Calendar, make its event details public,
and manage editors through Google's sharing settings. Set
`VITE_GOOGLE_CALENDAR_ID` for a local Biotron build; CI uses the public GitHub
repository variable `GOOGLE_CALENDAR_ID`. Until set, `/calendar` clearly says
the calendar is not available. The page embeds Google Calendar and offers
open/subscribe links; it needs no API key.

For Sprinter, enable the Google Calendar API in a Google Cloud project and
configure `GOOGLE_CALENDAR_ID` and a backend-only `GOOGLE_CALENDAR_API_KEY`,
restricted to that API. Sprinter expands recurring events through Google's
API and verifies cancellations before notifying Discord. Its configured team
calendar replaces the old project/subteam scope tree. See
[Sprinter](apps/sprinter/README.md) for migration details.

## CI and infrastructure

PRs target `main`. Rebase before merging, and use a merge commit. GitHub Actions
runs the same mise tasks as local development, plus CodeQL. It neither publishes
images/packages nor deploys on main pushes or version tags. Build and run images
locally through `scripts/launch`; no release automation remains in this repository.

The Compose stack, edge, migrations, and Infisical configuration remain under
`infra/`. GitHub credentials and calendar configuration are external setup;
secrets stay outside Git. Updating code never drops database schemas or volumes.
See [infrastructure](infra/README.md) for the remaining runtime setup.
