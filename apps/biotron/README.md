# Site

Site is the public BioTron team website. It is frontend only: React, Vite,
and Three.js, served by Nginx. There is no backend and no database.

The pages are Projects, Sponsors, Calendar, and How to join. `/projects`
lists the current projects, then the past ones; `/past-projects` redirects
to `/projects#past`. Each project has a detail page with a 3D viewer.
`/calendar` embeds the public Google Calendar and provides open/subscribe links.
Set `VITE_GOOGLE_CALENDAR_ID`; a blank value shows a clear unavailable message.

The homepage is a scroll-driven tour of a Three.js workshop room. The camera
stops at the About board, EXO, EMG Fabric, and e-NABLE, and a panel shows
each stop's content. Phones narrower than 640px, phones held in landscape,
browsers without WebGL, and reduced-motion visitors get the same content as
a stacked page instead. Both heroes read the same two lines, `Welcome to`
then `Biotron.` The 3D models are procedural placeholders;
`frontend/public/models/README.md` says how to replace them with GLB files.
The scenes' lighting files are self-hosted in `frontend/public/hdri`
(CC0, from Poly Haven), and a failed scene falls back to the stacked page
rather than a blank one.

This app was the `Biotron-Site` repository, then `apps/site`. Its Compose project is
`biotron-biotron` when it runs alone. The edge Nginx in `infra/` proxies to the
alias `biotron-web`.

## Layout

| Path | What |
|------|------|
| `frontend/src/pages/` | One component per route. |
| `frontend/src/sections/` | Homepage sections: flythrough, stacked page, sponsors, join. |
| `frontend/src/three/` | Canvas, camera rig and path, workshop room, hotspots, models, detail viewer. |
| `frontend/src/components/` | Nav, footer, stop popup, buttons, animation helpers. |
| `frontend/src/lib/` | Lenis smooth scroll, GSAP, the scene store, hooks. |
| `frontend/src/data/` | Projects, past projects, sub-teams, stats, contact, sponsors. |
| `frontend/src/styles/` | `tokens.css`, `globals.css`, `ui.css`. |
| `frontend/public/models/` | Where GLB models go. Its README explains the swap. |
| `docker-compose.yml` | `biotron-web` on the `biotron` network. |
| [Infisical settings](../../infra/infisical/README.md) | Configuration keys and secret injection. |

## Run

Start the site from the monorepo root:

```bash
scripts/with-secrets stack scripts/launch infra
scripts/with-secrets stack scripts/launch web --build --no-exogui --no-sprinter
```

`./scripts/launch web --build` starts every app instead. `scripts/with-secrets stack` injects the selected Infisical environment.
No application dotenv files are loaded.

The site is at http://localhost:5173, bound to `127.0.0.1`. The image builds
from the repository root so that it can see `packages/style`. The calendar
page shows its unavailable state until a public Google Calendar ID is set.

## Develop

Run `mise install` and `mise run setup` at the repository root, then
`npm run build -w packages/style`. For frontend development:

```bash
scripts/with-secrets biotron npm run dev -w apps/biotron/frontend      # http://localhost:5173
scripts/with-secrets biotron npm run build -w apps/biotron/frontend    # tsc, then vite build
npm run lint                           # Oxlint, from the root
```

Dev, built preview, and Compose all use 5173. Run one mode at a time;
`strictPort` makes a conflict fail rather than silently changing the URL.
Port 8080 is reserved for a future API; this site has no backend.

Verify a Three.js change in the rebuilt container, in a real browser. Scroll
to the stop the change touches and hold there; `three/CameraPath.ts` sets
where each stop dwells. Keep the hero's resting offset on
`.flythrough__hero-content`; GSAP animates `.flythrough__hero`, and a
transform on both makes the first scrolled pixel jump.

## Environment

Infisical stores `BIOTRON_*` settings. Compose consumes those names directly;
`scripts/with-secrets biotron` maps them to native `VITE_*` names for Vite.
Dotenv loading is disabled, including in the SEO build plugin.

- `WEB_PORT` is the host port of `biotron-web`. Default `5173`.
- `VITE_GOOGLE_CALENDAR_ID` identifies the public team calendar to embed.

The calendar ID is compiled into the bundle. Compose passes it as a
build arguments, so a change needs a rebuild.

## Design

The site has one theme, dark. `frontend/src/styles/tokens.css` is the
reference palette that the other apps' dark mode follows: page `#070b0e`,
surfaces `#0e151b` and `#131c24`, white text, `#9fb0ba` muted text.
`@biotron/style` carries the same values as its dark `--biotron-*` tokens.

Purple `#160b6c` is the highlight, as `--accent`. Blue `#3050b0` is
secondary, as `--accent-secondary`. Pale blue `#aedbfc` does not appear
anywhere in the site.

The header shows the wordmark from `@biotron/style` in its white form. The
favicon is the hand mark; the `biotronFavicon` Vite plugin serves it at
`/biotron-hand.png` and `index.html` links it.

Copy is active, concrete, and short. Do not use em dashes in site copy.

Contact channels live in `CONTACT` in `frontend/src/data/projects.ts`: the
email `biotron@uwaterloo.ca`, Instagram `@uwaterloo_biotron`, and the Discord
invite. The footer shows the email and Instagram; the Join page shows
Discord. There is no Facebook link. The Instagram mark is drawn in
`components/InstagramIcon.tsx` because `lucide-react` 1.x has no brand icons.

## Public routes and SEO

`frontend/src/data/seo.ts` owns public routes, titles, and descriptions.
The build writes static HTML, sitemap.xml, robots.txt, and llms.txt from it.
Add new routes there as well as in React; Nginx serves 404 for an unknown file.
Use `VITE_SITE_URL` for the public origin and keep the canonical URL consistent.
The shared inline theme bootstrap must remain byte-identical across frontends;
its hash is part of the edge CSP and is checked by the runtime tests.
