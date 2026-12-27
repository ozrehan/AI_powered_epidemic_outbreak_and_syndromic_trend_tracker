# Phase 1 — Data foundation

Product database for the epidemic tracker. Postgres 16 + TimescaleDB
is the ONLY source of truth. There is no CSV live-read path: the CSV
is input to the loader, nothing else.

## Layout

```
db/
  migrations/001_init.sql            # sources, districts, disease_reports, load_runs, live view
  migrations/002_legacy_cases_weekly.sql  # migrates old Day 3 cases_weekly, if present
  migrate.py                          # applies migrations in order, records versions
  load.py                             # validates + flags + loads epiclim_clean.csv
  district_mapping.csv                # 795 state-district pairs -> LGD codes (582 matched)
  district_mapping_review.csv         # 213 unmatched pairs for human review (never guessed)
  tests/test_load.py                  # pytest: pure + DB tests
  README.md                           # this file
```

## One-command setup

Windows (PowerShell, Docker Desktop running):

```powershell
.\setup.ps1
```

Linux / macOS:

```bash
./setup.sh
```

What it does: checks Docker, starts Postgres 16 + TimescaleDB on
port 5432, waits until it answers, applies migrations, then loads
`data/epiclim_clean.csv` (you copy that file in first — it is not
in Git). If the CSV is missing it stops and tells you where to put
it. It prints a summary: rows loaded, flags, and the load_runs id.

Manual equivalent (same on Windows and Linux):

```bash
docker compose up -d db
python db/migrate.py --db postgresql://epidemic:YOUR-PASSWORD@localhost:5432/epidemic_tracker
python db/load.py --db postgresql://epidemic:YOUR-PASSWORD@localhost:5432/epidemic_tracker
```

Set `DATABASE_URL` instead of passing `--db`. Never use the
password `changeme` — set `POSTGRES_PASSWORD` in a `.env` file
(never committed); `setup_native` generates a random one.

## The loader

`python db/load.py --db <url> [--dry-run] [--accept-new-version] [--allow-test]`

- The MD5 IDENTIFIES the file. A file already loaded is skipped
  (idempotent). A different MD5 is refused unless
  `--accept-new-version` is given. Rows already present (same content
  hash + occurrence) are never counted twice.
- A missing week means UNKNOWN, never zero. No zero-filled rows.
- Duplicates are KEPT and flagged: exact groups 10 groups / 20 rows;
  same-key groups 496 groups / 1,096 rows.
- Outliers are FLAGGED, never deleted: cases > 10,000, or > 10x the
  median of that district-disease's EARLIER reports in the past 52
  weeks (strictly earlier dates only). 91 rows on this file; 3,762
  rows have no earlier report, so only the 10,000 rule applies.
  Note: an earlier count of 90 counted same-date rows as "earlier";
  this loader does not, because same-week duplicates are not history.
- deaths > cases is FLAGGED, never rejected (0 rows in this file).
- Temp outside 0–45 °C is FLAGGED as implausible, never dropped
  (282 rows). See docs/VARIABLES.md for what Temp/preci/LAI mean.
- is_test rows are refused unless `--allow-test`, and are excluded
  from `v_disease_reports_live` by the database itself.

## District mapping (LGD)

`district_mapping.csv` maps every one of the 795 state-district
pairs in the file to an LGD district code. Source: the Local
Government Directory (lgdirectory.gov.in), 790 districts, as
published 25 Dec 2026. The official site's download page is a
JavaScript app with no direct CSV link, so the list was taken from
the ramseraph opendata mirror of the LGD daily archives
(https://ramseraph.github.io/opendata/lgd/, metadata published
2026-12-25T08:06:11Z, 790 rows, fields district_code,
district_name, state_code, state_name, census 2001/2011 codes).
Matching is by normalised name within state; a second pass strips
parenthetical headquarters qualifiers ("Darrang (Mangaldoi)" →
"Darrang"). Result: **582 matched, 213 unmatched, 0 ambiguous.**
Unmatched pairs are mostly renames after 2009 (e.g. Ahmednagar →
Ahilyanagar, Aurangabad → Chhatrapati Sambhajinagar, Anantapur →
Ananthapuramu), splits (Andaman → South/North & Middle Andaman),
and the 2020 merger of Dadra & Nagar Haveli with Daman & Diu.
They are listed in `district_mapping_review.csv` for a human to
resolve — codes are never guessed. Unmatched districts load with
`lgd_code = NULL`, `mapping_status = 'unmatched'`, and still work
in every query by their original name.

## Migrations

`db/migrate.py` applies `db/migrations/*.sql` in filename order and
records each version in `schema_migrations`. Re-running is a no-op.
Migration 002 migrates the old Day 3 `cases_weekly` table if it
exists; on a fresh database it does nothing. Both paths end at the
same schema version — the tests check this.

## Tests

```bash
python -m venv .venv-phase1
.venv-phase1/bin/pip install -r db/requirements.txt
.venv-phase1/bin/python -m pytest db/tests/ -v          # pure tests only
TEST_DATABASE_URL=postgresql://.../phase1_test \
  .venv-phase1/bin/python -m pytest db/tests/ -v        # + DB tests
```

Migration 003 (`003_model_runs_alerts.sql`) also creates the
`model_runs` (seeded with the 4 verified Day 1/Day 2 scores) and
`alerts` (Day 3 shape) tables, so the backend's `GET /models`,
`GET /alerts` and `POST /alerts/check` work against the Phase 1
database. The alert lifecycle itself is Phase 4.

DB tests use a scratch database (they `DROP SCHEMA public CASCADE`
first) — never point them at real data.

## What Phase 1 does NOT do

- No forecasting, no alerts, no SMS/email (Phases 2 and 4).
- No clinic reports, no IDSP PDF import (Phase 3).
- No users table yet — users move into Postgres in Phase 6; the old
  JSON user store and demo accounts were removed in Phase 1 (see
  build/backend/AUTH-SETUP.md).
- No TimescaleDB hypertable if the extension is not installed: the
  migration then leaves `disease_reports` as a plain table and notes
  it. Production must use the TimescaleDB image in docker-compose.yml.
- The old Day 3 files under `build/database/` are untouched legacy
  and are not used by this setup.
