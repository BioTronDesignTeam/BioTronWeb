# Per-app GitHub authentication

ExoGUI and Sprinter both call `NewFromEnv(appID, frontendURL)` and mount their
own handlers using `Mount(mux)`. The shared package handles OAuth/PKCE,
signed state, sessions, GitHub App installation-token renewal, and route
middleware. No Auth process or authentication database is required.

| App | Required GitHub organization role |
| --- | --- |
| ExoGUI `live`, `historical` | Active member or owner |
| ExoGUI `commands` | Active owner |
| Sprinter `admin` | Active owner |

GitHub identifies an owner as membership role `admin`. Repository admins and
team maintainers are not organization owners. An invitation must be accepted;
outside collaborators do not count. Each protected request resolves the
immutable account ID and reads current membership. No role is cached or
trusted from the session. GitHub errors fail closed with 503.

## Setup

Create a GitHub App on BioTronDesignTeam, give it Organization permissions →
Members → Read-only, and install it on the organization. No repository write
permissions are needed. Configure independent apps/credentials and signing
keys per application/environment. Keep user authorization token expiration on.
Webhooks and device flow are not required. Set the callback to the relevant URL:

| App | Local callback | Deployed callback |
| --- | --- | --- |
| ExoGUI | `http://localhost:8081/auth/github/callback` | `https://exogui.<domain>/api/auth/github/callback` |
| Sprinter | `http://localhost:8082/auth/github/callback` | `https://sprinter.<domain>/api/auth/github/callback` |

The backend needs `GITHUB_ORG`, `GITHUB_APP_ID`, `GITHUB_APP_CLIENT_ID`,
`GITHUB_APP_CLIENT_SECRET`, `GITHUB_APP_PRIVATE_KEY`, `SESSION_SIGNING_KEY`
(at least 32 random bytes), `OAUTH_CALLBACK_URL`, `FRONTEND_URL`, and
`COOKIE_SECURE`. The private key is the complete RSA PEM; literal `\n`
sequences are supported. Keep credentials out of browser builds. The root environment file uses `EXOGUI_*` and
`SPRINTER_*` names. Compose reads them directly; `scripts/with-env <app>`
maps that app's keys to native names from the selected environment file. Supply each frontend/callback URL explicitly, and
set `COOKIE_SECURE=true` for HTTPS environments. No deployment script derives them.

Production uses HTTPS, `__Host-` host-only cookies, HttpOnly and SameSite=Lax.
Only explicit localhost development permits `COOKIE_SECURE=false`. Cookie
names, JWT issuers/audiences and signing keys isolate apps, including on
localhost. The signed session holds an account ID, not permissions or GitHub
tokens, and expires after eight hours.

## Routes and middleware

- `GET /auth/github/login`: signed ten-minute state and PKCE, then GitHub.
- `GET /auth/github/callback`: validates state, exchanges the code, verifies
  identity and active role, then redirects to the configured frontend.
- `POST /auth/logout`: expires this app's browser cookie; requires
  `X-Requested-With: XMLHttpRequest`. No cross-app/global sign-out exists.
- `GET /v1/auth/status`: the app's current operator and permission map.
- `Require(permission)`: protects a whole route prefix, sets the actor, and
  refuses mutation requests without the same CSRF header.

Signed-out requests return 401, insufficient permissions 403, and GitHub
outages 503. Unknown permissions are always false. Browser logout cannot
revoke a copied stateless cookie; rotating that app's signing key revokes all
its sessions. Removing membership or demoting an owner applies on the next
protected request regardless of the cookie lifetime. GitHub API rate limits
apply: every protected request checks membership rather than trusting stale
owner privileges. The `authclienttest` identity fixture supports middleware regression tests;
production backends use only `NewFromEnv`. There is no central-service client.
