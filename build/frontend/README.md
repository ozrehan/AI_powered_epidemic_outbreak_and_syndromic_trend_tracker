# Frontend — Stage 5: Map-First Command Screen

A map-first command screen for the epidemic tracker. React 18 + TypeScript + Vite,
Tailwind CSS, MapLibre GL for the map, hand-rolled shadcn-style components
(`src/components/ui.tsx` — the shadcn CLI was not used; the primitives match the
same look with no extra tooling).

## Screens (state-based routing, no router dependency)

- **Map (Home)** — full-screen India map coloured by district risk, week slider,
  short alert feed, Nipah/AES cluster watch labelled "investigate". Grey = NO DATA,
  never "safe". Click a district for a side panel: trend, reason, freshness, next
  action, hospital-reported free beds, role-gated lab entry.
- **Report** — clinic report form, mobile-first, under 30 seconds, works offline
  (queued on the device with a queue note).
- **Alerts** — filter, acknowledge, close, delivery status, recipient + threshold
  settings (admin). Ack/close and settings are stored on the device until the
  server endpoints exist.
- **Admin** — users (not available yet), CSV import (`POST /ingest`), data
  freshness + errors (`GET /data-status`), district mapping review.
- **About the data** — the ONE place long explanations live: sources, dates,
  limits, licences, map-shape vintage.

## Rules the UI follows

- Every number shows its source and date. No number is invented: a missing
  endpoint shows "not available".
- Beds: only hospital-reported free beds with a timestamp (`GET /api/v2/beds`).
  The old "beds needed from forecast" display is gone and is never rendered,
  even though `GET /beds` still returns it.
- Light and dark themes (toggle in the header). Keyboard access: visible focus,
  Esc closes the district panel. Usable at 360px wide.

## APIs used

Existing (Day 4): `GET /`, `/trend`, `/forecast`, `/beds` (not rendered),
`/alerts`, `/states`, `/districts`, `/nipah/clusters`, `/data-status`, `/models`,
`POST /ingest`, `POST /lab-results`, `POST /auth/login`.

New (Stage 5, backend team building in parallel — every call guarded):
`GET /api/v2/risk-map`, `GET /alerts/v2` (falls back to `GET /alerts`),
`POST /clinic/reports`, `GET /events` (SSE), `GET /api/v2/beds`.
Still missing from the backend: `GET /api/v2/risk-map`, `GET /alerts/v2`,
`POST /clinic/reports`, `GET /events`, `GET /api/v2/beds`,
`GET /admin/users`, `POST /alerts/{id}/ack`.

## Map shapes

`public/data/india_districts.geojson` (755 features), Census 2011-era shapes,
provisional — not current official boundaries. Source:
https://raw.githubusercontent.com/datta07/INDIAN-SHAPEFILES/main/INDIA/INDIA_DISTRICTS.geojson
(MIT). See About the data in the app and `docs/UI-SCREENSHOTS.md`.

## Run

```bash
npm install
npm run dev     # http://localhost:5173 — proxies /api to the backend on :8000
npm run build   # tsc + vite build
npm run preview # serves the build, same proxy
```

The backend must be running for live numbers; without it the map shows district
shapes only and every data panel says "not available".
