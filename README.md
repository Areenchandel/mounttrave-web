# MountTrave web

Editorial landing and booking experience for MountTrave.
Next.js 16 (App Router) · TypeScript · Tailwind CSS v4 · Framer Motion · Lucide.

## Quick start
```bash
npm install
cp .env.example .env.local   # optional: point at your API
npm run dev                  # http://localhost:3000
npm run build                # static export to ./out
```

## Structure
```
app/
  layout.tsx              Instrument Serif + Inter, theme bootstrap script
  page.tsx                renders <Landing />
  globals.css             design tokens + three theme blocks
components/
  Landing.tsx             page composition, search state, data loading
  layout/  Navbar.tsx (floating pill + theme switcher)  UserMenu.tsx (Login, or the account menu)  Footer.tsx
  auth/AuthPage.tsx       /login and /signup
  account/                /bookings (MyBookings.tsx) and /admin (AdminPanel.tsx)
  sections/
    Hero.tsx              full-bleed photo, scrims, contour overlay
    TripSearch.tsx        multi-field search pill (where / when / guests)
    DestinationBento.tsx  bento grid of the four regions
    Approach.tsx          principles + interactive contour map
    Journeys.tsx          filter bar + spotlight cards (save, compare)
    BookingDrawer.tsx     slide-over: trek detail, booking, reservation status
    Experiences.tsx  Closing.tsx
  trek/
    FilterBar.tsx         search, sort, region / difficulty / season chips, price range
    TrekDetail.tsx        itinerary accordion, elevation, inclusions, packing checklist
    BookingForm.tsx       cost calculator (trekkers, batch, add-ons) + reservation form
    SeatBadge.tsx         live seat availability
    Compare.tsx           compare tray + side-by-side dialog (2-3 treks)
  ui/
    Photo.tsx             responsive srcset, lazy load, graceful failure
    ContourField.tsx      cursor-reactive SVG topographic lines
    RidgeLine.tsx         hairline mountain divider
    SpotlightCard.tsx     cursor spotlight + 3° tilt
    ThemeSwitcher.tsx     Alpine / Obsidian / Earth
    primitives.tsx        Button, Chip, SectionHead, Reveal
lib/
  api.ts                  API client (NEXT_PUBLIC_API_URL), mock transport, formatters
  live.ts                 live seat counts and booking status (WebSocket, with HTTP polling as the fallback)
  types.ts                response types (see API_CONTRACT.md)
  catalog.json            copy of backend/app/seed_data.json (bundled fallback catalogue)
  mock-data.ts            loads catalog.json, rolls past dates forward
  filters.ts  pricing.ts  filter/sort rules, price estimate (the API recalculates the total)
  use-stored-list.ts      localStorage lists: saved treks, compare, packing ticks
```

## Design system
- Components only use semantic tokens: `bg-canvas`, `bg-surface`, `text-ink`, `text-muted`, `border-line`, `bg-accent` ...
- Each visual direction is one CSS block in `app/globals.css` (`[data-theme="alpine" | "obsidian" | "earth"]`).
  Add a direction by adding a block and an entry in `components/ui/ThemeSwitcher.tsx`.
- Elevation: `shadow-e1` (resting, includes the 1px hairline), `shadow-e2` (hover/floating), `shadow-e3` (overlays).
- Spacing in 8px steps; type: Instrument Serif for display, Inter for UI and body.

## API
`lib/api.ts` reads `NEXT_PUBLIC_API_URL`. With no URL (or `NEXT_PUBLIC_USE_MOCK=true`) it uses an in-browser mock
with the same shapes, including bookings that go PENDING then CONFIRMED (the SQS worker in the real system).
Endpoints used: `GET /destinations`, `GET /experiences`, `GET /journeys`, `GET /journeys/{slug}`,
`GET /treks/{slug}/availability`, `GET /addons`, `POST /bookings` (with `Idempotency-Key`), `GET /bookings/{id}`, and the WebSocket `/ws/treks`. See `API_CONTRACT.md`.

## Running against the real backend
Needs Docker. Works the same in PowerShell, Git Bash, macOS and Linux:

1. Create `.env.local` in the repo root (or copy `.env.example`) with:
   ```
   NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
   NEXT_PUBLIC_USE_MOCK=false
   ```
2. Terminal 1: `cd backend`, then `docker compose up --build` (API on http://localhost:8000/api/v1/docs).
3. Terminal 2: `npm run dev` (restart it if it was already running, so it picks up `.env.local`).

See `backend/README.md`. Delete `.env.local` and the site goes back to the in-browser mock.

## Photography
Trek photos are Unsplash URLs in `backend/app/seed_data.json`; the hero and closing photos are in `lib/mock-data.ts` (`PHOTOS`). `Photo` builds a responsive `srcset` from them.
Swap the URLs for your own S3/CloudFront photography when ready. If an image fails to load, a toned contour
panel is shown instead of a broken image.

## CI/CD
`.github/workflows/ci.yml` runs on every pull request and on `main`: type check and build, ruff and pytest (real Postgres),
Trivy and Checkov code scans, then both Docker images are built, smoke-tested (the API test takes a booking through SQS to
`CONFIRMED`) and scanned. A HIGH or CRITICAL finding that already has a fix fails the build; those without a fix are listed in the run summary.
`CI passed` is the one check that stands for the whole pipeline.

On `main` the tested images are pushed to GHCR. Pin the commit tag, which is never reused by another commit:
```
ghcr.io/areenchandel/mounttrave-api:sha-<commit>   # API, worker and migrate job
ghcr.io/areenchandel/mounttrave-web:sha-<commit>   # static site on the in-browser sample data
```
Smoke tests also run locally: `docker build -t mounttrave-api:local backend && bash .github/scripts/smoke-api.sh`.

## Deploy
- **Vercel (production, free):** import the repo, root directory = repo root, framework Next.js. Set
  `NEXT_PUBLIC_API_URL=https://<your-api>.onrender.com/api/v1` and `NEXT_PUBLIC_USE_MOCK=false`. Nothing reads the local file system.
- **Static export (nginx/S3):** `STATIC_EXPORT=true npm run build` writes `./out` (the Dockerfile does this).

### Backend cold starts
The free API sleeps when idle. `lib/api.ts` pings `/healthz` on page load to wake it, shows the bundled
catalogue if a read fails with a network error or 502/503/504, and retries a booking for about 50 s with the
same Idempotency-Key (the API dedupes it, so a retry can't double-book).

### Status page (`/status`)
Live health comes from the API (`GET /api/v1/status`). Uptime, error budget (SLO: 99.5% over 30 days), response times and
incidents come from UptimeRobot through `app/api/uptime/route.ts`, so they still show while the API is down.
1. In UptimeRobot (free) create two HTTP monitors, 5-minute interval, named **MountTrave API** (`https://<your-api>.onrender.com/healthz`)
   and **MountTrave Website**. Only monitors whose name starts with "MountTrave" are published.
2. Create a **read-only** API key and set it in Vercel as `UPTIMEROBOT_API_KEY` (server-only), then redeploy.

The 5-minute check also keeps the Render service awake: about 744 of its 750 free hours in a 31-day month, so don't run a
second always-on free service in the same Render workspace. Without a key the page says that no history is connected.

### Architecture page (`/architecture`)
How a booking, a release and a rollback work, what runs where, and the cost. All text and numbers are in `lib/architecture.ts`:
add a row there when a part is added, and only list what is built and measured.

## Repo layout
```
/            Next.js site (Vercel)
backend/     FastAPI API + worker (Render/Koyeb + Neon), docker-compose for local
docs/        design decisions, an outage postmortem and the cost story
loadtest/    k6 load tests and the before/after numbers for the Redis cache
infra/       local Kubernetes lab: GitOps canary releases with automatic rollback (see infra/README.md)
render.yaml  Render blueprint for the API
```

## Adding or changing a trek
1. Edit `backend/app/seed_data.json`, then `cp backend/app/seed_data.json lib/catalog.json`.
2. `cd backend && alembic upgrade head && python -m app.seed`. Re-seeding updates text and prices (except of treks an admin has changed) and never touches
   seat counts or bookings on departures that already exist.
