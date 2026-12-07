# BioTronStyle

Shared UI component library for BioTron frontends. It owns the BioTron palette,
brand assets, authentication surface, light/dark slider, account menu, and
button primitives without requiring Tailwind or another CSS framework.

## Layout

| Path | What |
|---|---|
| `src/` | Exported React components, types, and shared CSS |
| `../../mise.toml` | Native toolchain and shared validation tasks |
| `package.json` | Library exports and package metadata |

Run `mise install` and `mise run setup` at the repository root, then use
`npm run build -w packages/style` and `npm test -w packages/style`.
Library-only dev/preview commands use port 5176 with strict port checking.

BioTronStyle is a build-time dependency for other frontends. It has no runtime
container, environment file, database, or production service.

The app workspaces depend on `@biotron/style` through the root npm workspace.
Import the components and stylesheet:

```tsx
import { AuthScreen, ThemeToggle, UserMenu } from '@biotron/style';
import '@biotron/style/styles.css';
```

## Sessions

`src/auth` supplies the shared session UI for ExoGUI and Sprinter. The public
site does not mount it. Each tool uses its own API and host-only session cookie.

```tsx
<SessionProvider authUrl={API_URL} permissions={['admin']}>
  <RequireAuth productName="Sprinter" permission="admin">{page}</RequireAuth>
</SessionProvider>
```

- `useSession()` exposes `status`, `operator`, `can(permission)`, `login`,
  `logout`, `refresh`, and `expire`. Status is `loading`, `anon`, `authed`,
  or `unavailable`. Call `expire` after an API answers 401.
- The provider checks the app's `/v1/auth/status`, retries failures, and checks
  again on focus and every ten minutes. Each request times out after eight seconds.
- `RequireAuth` shows loading, sign-in, an outage screen, or `AccessDenied`
  before the protected page. GitHub membership and owner checks run on the backend.
- `AccountControls` shows the theme switch and account menu. Sign out ends
  this browser's session in this app.
- `UserMenu` is a disclosure, not an ARIA menu: its button opens a panel of
  ordinary buttons reached with Tab. Escape closes it and returns focus to
  the button; moving focus out of it also closes it.
- `authStrings` holds every user-facing word about signing in, roles, and
  permissions. `friendlyError` turns raw server refusals into those words.

## Theme bootstrap

Every frontend must keep the full theme bootstrap directly in its
`index.html`, before the application module. React runs too late to prevent a
white flash on a stored dark-mode visit. The bootstrap reads the shared
`biotron-theme` cookie, toggles the `dark` class on `<html>`, sets
`color-scheme`, and paints the palette's dark or light page colour
immediately.

The theme toggle writes the cookie for the last two labels of the page's
hostname, such as `uwbiotron.ca` for `calendar.uwbiotron.ca`, so the
preference crosses application subdomains. BioTron's domains never sit under
a multi-part suffix such as `co.uk`, so two labels is enough. On `localhost`,
any other name without a dot, and an IP address the cookie is host-only;
cookies ignore ports, so it still crosses local development ports.
`ThemeToggle` also checks the cookie while a page is open, allowing
already-open applications to follow a change made in another tab.

## Palette

- Ink: `#16033c`
- Deep: `#160b6c`
- Soft: `#aedbfc`
- Accent: `#3050b0`
- White: `#ffffff`
