# Licences & terms — AI-Powered Epidemic Outbreak & Syndromic Trend Tracker

Checked 25 December 2026. Each entry states the licence as found on
the project's own site / repository. Where a licence could not be
verified it is marked **unverified — check before release**; nothing
here is guessed. This file is not legal advice — re-check each entry
before a public release or a deployment for a health authority.

## Data

### EpiClim dataset — CC BY

- Source: Zenodo record 14580510,
  https://doi.org/10.5281/zenodo.14580510
- Paper: Kaur et al., arXiv:2501.18602 ("EpiClim: Weekly
  District-Wise all-India multi-epidemics Climate-Health Dataset
  for accelerated GeoHealth research").
- Licence: **CC BY 4.0** — confirmed via the Zenodo API on 25 Dec 2026
  (record metadata `license.id: cc-by-4.0`, access right: open).
- Terms in plain words: you may use, share and adapt the data for
  any purpose, including commercial use, as long as you give
  appropriate credit to the authors, link to the licence, and say
  if you changed it. The dataset itself was compiled from the
  Government of India's Integrated Disease Surveillance Programme
  (IDSP) portal and other open sources — cite both the dataset
  (DOI above) and the paper (arXiv:2501.18602) wherever the data
  is shown or the results are published.

### District boundaries — BharAtlas LGD districts 2026, CC-BY-4.0

- Source: BharAtlas, "Districts (2026)" — 792 districts, source LGD
  (Local Government Directory) via NIC Bharatmaps, updated
  2026-12-06. Download: https://data.bharatlas.com/admin/districts/LGD_Districts.b80d1427.geojson
  (121.8 MB, downloaded 26 Dec 2026).
- Licence: **CC-BY-4.0** — give credit to BharAtlas / LGD.
- What the app ships: the file simplified in the repo (Shapely
  simplify 0.006°, coordinates rounded to 4 decimals) as
  `build/frontend/public/data/india_districts.geojson` — **786 drawn
  districts**; 6 Ladakh districts created 27 Apr 2026 (Sham,
  Changthang, Nubra, Zanskar, Drass, Sankoo) are in the LGD list but
  have no drawn geometry in the source yet, so Ladakh is drawn as Leh
  + Kargil. State outlines (`india_states.geojson`, 36 states/UTs)
  are dissolved from the same district file, so state and district
  borders agree.
- Replaces: the datta07/INDIAN-SHAPEFILES file (755 districts,
  MIT licence, updated 2014) used until 26 Dec 2026 — it held all 36
  states/UTs but was missing 37 newer districts (e.g. Rajasthan 41
  vs 33, Nagaland 17 vs 12, Sikkim 6 vs 4).

### Health Dynamics of India (MoHFW) — government publication, cite it

- Sources (both loaded 26 Dec 2026 into `hospital_infrastructure`):
  - **2022-23 edition**, Annexure I, as on 31.03.2023 — transcribed
    from Lok Sabha Unstarred Q.1000, answered 25 July 2025
    (https://sansad.in/getFile/loksabhaquestions/annex/185/AU1000_LIR76k.pdf?source=pqals),
    which reproduces the HDI 2022-23 bed table. Proof in repo:
    `proofs/health-dynamics-2022-23-annexure-lok-sabha-q1000.pdf`.
  - **2024-25 edition**, Tables 6 & 7, as on 31.03.2025 —
    https://www.mohfw-dohfw.gov.in/static/uploads/2026/10/ad371537b4765ba9d19b44c338e099d6.pdf
    (MoHFW site, downloaded 26 Dec 2026). Proof in repo:
    `proofs/health-dynamics-2024-25.pdf`.
- Licence: **no licence statement on either PDF** — these are
  Government of India publications, not open-licensed datasets.
  Treat them as citable public data: reproduce the numbers with
  the source name, publication and as-on date on every screen and
  document that shows them (the app does this), and do not claim
  any licence for them. The 2022-23 figures are also the figures
  in the Lok Sabha reply, a parliamentary record.
- The Dataful HMIS bed table (https://dataful.in/datasets/24764/)
  was **not** downloaded and **not** used (its download is
  login-gated; all direct download URLs returned 404 on
  26 Dec 2026), so its terms were not verified and it is not a
  source in this project. If it is ever used, check Dataful's
  terms first and record them here.

## Backend — database & server

### PostgreSQL — PostgreSQL Licence

- Source: https://www.postgresql.org
- Licence: **PostgreSQL Licence** (a permissive, BSD/MIT-style
  licence). Free to use, copy, modify and distribute, including
  commercially, provided the copyright and licence notices are
  kept. No copyleft: using PostgreSQL does not force this
  project's own code to be open-sourced.

### TimescaleDB — Apache-2.0 (core) + Timescale License (Community features)

- Source: https://github.com/timescale/timescaledb
  (maintainer now trades as Tiger Data; licence page:
  https://www.tigerdata.com/legal/licenses)
- Licence: **dual**. Code outside the repository's `tsl`
  directory is **Apache License 2.0**; code inside `tsl`
  (compression / columnstore, continuous aggregates, retention
  policies, the job scheduler, gapfill) is under the
  source-available **Timescale License (TSL)**.
- Terms in plain words: both editions are free to run yourself,
  including commercially. The TSL forbids offering TimescaleDB
  itself as a hosted database-as-a-service (and has conditions
  on value-added services built on it). This project runs its own
  database on one laptop / server and does not resell database
  hosting, so the TSL's service restriction does not bite — but
  check the current TSL text before any hosted deployment, and
  note which edition is actually installed (the Docker image
  `timescale/timescaledb:latest-pg16` ships the Community
  Edition, i.e. the TSL parts are present).

### FastAPI — MIT

- Source: https://github.com/fastapi/fastapi
- Licence: **MIT**. Free to use, copy, modify and distribute,
  including commercially, provided the copyright notice and
  licence text are kept.

### uvicorn — BSD-3-Clause

- Source: https://github.com/encode/uvicorn
- Licence: **BSD-3-Clause**. Free to use, copy, modify and
  distribute, including commercially, provided the copyright
  notice, the licence conditions and the disclaimer are kept, and
  the project name is not used to endorse derived products
  without permission.

### pandas — BSD-3-Clause

- Source: https://github.com/pandas-dev/pandas
- Licence: **BSD-3-Clause**. Same permissive terms as uvicorn
  above.

### psycopg2-binary — LGPL-3.0 (with exceptions)

- Source: https://github.com/psycopg/psycopg2
  (licence text: https://www.psycopg.org/docs/license.html)
- Licence: **GNU Lesser General Public License v3.0 (LGPL-3.0)**,
  with a special exception permitting linking with the OpenSSL
  library.
- Terms in plain words: psycopg2 is used here unmodified, through
  its public interface, as a library — the LGPL's copyleft
  applies to the library itself, not to this project's own code,
  and the linking exception expressly permits that use. Do not
  modify psycopg2 itself without reading the LGPL first; if the
  library is ever redistributed, the LGPL requires that users be
  able to replace it with a modified version.

### pytest — MIT

- Source: https://github.com/pytest-dev/pytest
- Licence: **MIT**. Test tooling only — it is not shipped in the
  running server.

## Frontend

### React — MIT

- Source: https://github.com/facebook/react
- Licence: **MIT**.

### TypeScript — Apache-2.0

- Source: https://github.com/microsoft/TypeScript
- Licence: **Apache License 2.0**. Build-time tooling only — it
  is not shipped to the browser. (Apache-2.0 also requires that
  modified files carry a notice of the change; that matters only
  if TypeScript itself is ever modified or redistributed, which
  this project does not do.)

### Vite — MIT

- Source: https://github.com/vitejs/vite
- Licence: **MIT**. Build tooling only.

### Leaflet — BSD-2-Clause

- Source: https://github.com/Leaflet/Leaflet
- Licence: **BSD-2-Clause**. Free to use, copy, modify and
  distribute, including commercially, provided the copyright
  notice and disclaimer are kept. The map library is shipped in
  the dashboard bundle — keep its copyright notice in the build.

### Recharts — MIT

- Source: https://github.com/recharts/recharts
- Licence: **MIT**. Shipped in the dashboard bundle — keep its
  copyright notice in the build.

## Map tiles — covered separately

The dashboard's maps use **OpenStreetMap** tiles. Tile usage is
NOT covered by the Leaflet licence above: the tiles are data
served by a tile provider, and that provider's own terms apply.
**Check the tile provider's terms (and the OpenStreetMap
Foundation's Tile Usage Policy) before production use** — the
default public tile servers are a shared, rate-limited resource
for light use, not a production service, and heavy or
health-authority use needs either the provider's permission, a
paid tile service, or self-hosted tiles. Do not ship the
dashboard to real users on the default public tiles without
checking this first.

## Infrastructure (added 25 Dec 2026, Stage 0)

These are the images the full-stack `docker-compose.yml` pulls.
They are runtime infrastructure, not code in this repo.

### Docker images — base-image licences

- `timescale/timescaledb:2.31.2-pg16` — TimescaleDB (see the
  TimescaleDB entry above: Apache-2.0 core + Timescale License
  for Community features) on PostgreSQL 16 (PostgreSQL Licence).
  Pinned to 2.31.2-pg16 in `docker-compose.yml`; if the pull ever
  fails, the fallback is `timescale/timescaledb:latest-pg16`.
- `python:3.12-slim` (backend image) — Debian-based; Python itself
  is under the Python Software Foundation License, the Debian base
  is a mix of open-source licences. No licence action needed for
  running it, but do not redistribute the image as your own.
- `node:20-slim` (frontend image) — Debian-based; Node.js is MIT.
  Same note as above.

### LGD district list (mirror) — PROVISIONAL

- The district mapping in `db/district_mapping.csv` was built from
  the Local Government Directory list downloaded 2026-12-25 via
  the ramseraph opendata mirror of lgdirectory.gov.in (790
  districts). This is a **PROVISIONAL** source: a third-party
  mirror, not a download from lgdirectory.gov.in itself. The
  mapping is recorded as `PROVISIONAL mirror` in the
  `mapping_source` column. Before any official use, re-download
  the list from lgdirectory.gov.in (or confirm the mirror's
  contents against it) and re-run the match; renames are resolved
  ONLY against a cited official source, and unmatched districts
  stay in the review list (`db/district_mapping_review.csv`) —
  their data is never dropped by the loader.

## What is NOT in this file

- Transitive dependencies (libraries pulled in by the ones
  above) are not listed one by one. Before a release, generate
  the full list from the lockfiles (`pip freeze` /
  `package-lock.json`) and check any copyleft licences (GPL /
  AGPL) in it.
- The project's own code and documents have no licence chosen
  yet — pick one (e.g. MIT) before sharing the repo outside the
  team, and add a `LICENSE` file at the repo root.
- Bed totals ("Health Dynamics of India 2022-23 and 2024-25", MoHFW)
  and the WHO / NCDC / IDSP figures used in the docs are government
  publications, not software — cite the source wherever the
  numbers appear; they are not covered by any licence above (see
  the Health Dynamics entry under Data).
