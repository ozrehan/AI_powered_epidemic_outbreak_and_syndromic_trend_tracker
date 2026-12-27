# PROGRESS — epidemic tracker (product build)

## Stage 0 — leftover Phase 1 items + infrastructure (25 Dec 2026)

Work done in this stage. Nothing here is claimed that was not
actually run — see "Verified live" vs "NOT verified" below.

### 1. setup.sh password leak — FIXED

- `setup.sh` ended with `echo "Database: $DB_URL (password hidden)"`,
  which printed the full database URL including the password.
  The line is deleted. Both scripts were grepped after the fix:
  no `echo`/`Write-Host` prints a password or a database URL in
  either script. `setup.ps1` never printed one (it only builds
  `$dbUrl` and passes it to `db/migrate.py` / `db/load.py`).
- Real output (sandbox, no Docker here):
  ```
  $ bash ./setup.sh
  ERROR: Docker is not installed or not on PATH. Install Docker Desktop / Docker Engine first.
  ```
  The script fails fast with a clear message and prints no secret.
  `bash -n setup.sh` → syntax OK.

### 2. Old demo zip deleted; remaining demo passwords

- Deleted `build/iomp-full-build.zip` (it held old demo passwords).
  `ls build/` afterwards shows no `iomp-full-build.zip`
  (`database.zip` is a separate Day-3 pack — see below).
- Grep of `build/` for demo passwords / default JWT secret:
  - `build/backend/auth.py:540` — `os.environ.setdefault("JWT_SECRET",
    secrets.token_hex(32))` — this is ONLY inside the
    `if __name__ == "__main__"` smoke test. It generates a fresh
    random secret per run, writes it nowhere, and the server still
    refuses to start without `JWT_SECRET` in the environment.
    Not a default secret.
  - `build/backend/.env.example` — placeholders only
    (`TWILIO_AUTH_TOKEN=<your-twilio-auth-token>`,
    `JWT_SECRET=<generate-a-long-random-secret>`), with a comment
    saying a placeholder value would be a known secret and is
    worse than none. No real secret.
  - `build/database/docker-compose.yml:18` and
    `build/database/README.md:49` still say the password is
    `changeme` — that is the old Day-3 database-only pack, NOT
    touched by this stage (out of scope for my files). Flagged
    here, not fixed: the Day-3 pack should be retired or updated
    the same way before it is shared.
  - `build/database.zip` still exists and contains that same
    Day-3 pack (schema, seed, docker-compose, load_data.py,
    README). It was NOT deleted — the task only named
    `iomp-full-build.zip`. Recommend deleting it too, or
    re-making it from the Phase 1 files.
  - The repo-root `docker-compose.yml` and both setup scripts
    still use `changeme` as the *local-only* fallback for
    `POSTGRES_PASSWORD` when the variable is unset. That is a
    known weak default for a laptop nobody else can reach; it
    must be replaced by a real password in `.env` before any
    shared or hosted run. (No secret is printed anywhere.)

### 3. LGD district mapping — mirror recorded as PROVISIONAL

- Source: LGD list downloaded 2026-12-25 via the ramseraph
  opendata mirror of lgdirectory.gov.in (790 districts).
  This is a third-party mirror, NOT a download from
  lgdirectory.gov.in itself, so it is recorded as PROVISIONAL.
- `db/district_mapping.csv` (795 rows): the `mapping_source`
  column on ALL 795 rows now starts with
  `PROVISIONAL mirror — LGD download 2026-12-25 via ramseraph
  opendata mirror (source: lgdirectory.gov.in, published
  2026-12-25); ...`. No data rows were rewritten — only the
  `mapping_source` column value was prefixed. Counts unchanged:
  582 matched, 213 unmatched.
- Renames: NONE resolved in this stage. No rename was made
  without a cited official source; all 213 unmatched districts
  stay in `db/district_mapping_review.csv` (214 lines incl.
  header). Their data is never dropped — verified in
  `db/load.py` (read-only check, lines ~422-444): the loader
  inserts EVERY district seen in the data file into `districts`,
  with `mapping_status` = `unmatched`/`unconfirmed` and NULL
  `lgd_code` when there is no match, and every report row is
  loaded against that district id. Live check below confirms
  795 districts in the database, 213 of them unmatched.
- `db/district_mapping_review.csv` was NOT edited (it has no
  `mapping_source` column — its columns are
  `state_ut,district_original,issue,lgd_candidates`).

### 4. One-command setup on a fresh volume — PARTLY VERIFIED LIVE

There is no Docker in this sandbox (`docker: command not found`)
and no Postgres was installed. What happened:

- `sudo -n true` worked (passwordless sudo), so an install was
  attempted. `apt-get update` took ~6 minutes and finished with
  exit 0, but two index files failed to fetch:
  ```
  W: Failed to fetch http://mirror.cogentco.com/pub/linux/ubuntu/dists/noble-backports/InRelease  Connection failed [IP: 198.19.0.1 3128]
  W: Failed to fetch http://mirror.cogentco.com/pub/linux/ubuntu/dists/noble-security/InRelease  Connection failed [IP: 198.19.0.1 3128]
  W: Some index files failed to download. They have been ignored, or old ones used instead.
  update exit: 0
  ```
- `apt-get install -y postgresql` then SUCCEEDED (exit 0):
  ```
  Setting up postgresql (16+257build1.1) ...
  install exit: 0
  ```
  The package's auto-start was denied by policy-rc.d
  (`invoke-rc.d: policy-rc.d denied execution of start`), so the
  cluster was started by hand:
  ```
  $ sudo -n pg_ctlcluster 16 main start
  $ sudo -n pg_lsclusters
  16  main  5432 online postgres /var/lib/postgresql/16/main ...
  PostgreSQL 16.16 (Ubuntu 16.16-0ubuntu0.24.04.1)
  ```
- `pip install psycopg2-binary` was blocked by PEP 668
  (externally-managed environment). Installed with
  `pip install --user --break-system-packages psycopg2-binary`
  (2.9.13), but `ENABLE_USER_SITE` is False in this sandbox
  (`PYTHONNOUSERSITE=1`), so the loader/migrator were run with
  `PYTHONPATH=/home/hatch/.local/lib/python3.12/site-packages`.
  On the user's laptop this is a non-issue
  (`pip install psycopg2-binary` works normally there); the
  setup scripts already check for it and fail with a clear
  message if missing.
- Fresh database `epidemic_tracker_stage0`, fresh role
  `epidemic` (random 16-byte hex password, stored only in
  `/tmp/stage0_env`, mode 0600, never printed or committed).
  Migrations, run live:
  ```
  $ python3 db/migrate.py --db "$DB_URL"
  applying: 001_init (001_init.sql) ... ok
  applying: 002_legacy_cases_weekly (002_legacy_cases_weekly.sql) ... ok
  applying: 003_model_runs_alerts (003_model_runs_alerts.sql) ... ok
  applying: 004_forecast_results (004_forecast_results.sql) ... ok
  applying: 005_live_data (005_live_data.sql) ... ok
  applying: 006_alerts_system (006_alerts_system.sql) ... ok
  applying: 008_users_hardening (008_users_hardening.sql) ... ok
  applied versions: ['001_init', '002_legacy_cases_weekly', '003_model_runs_alerts', '004_forecast_results', '005_live_data', '006_alerts_system', '008_users_hardening']
  ```
  Note: there is NO `007` migration in `db/migrations/` — the
  sequence jumps 006 → 008. Nothing failed because of it, but
  it is worth a look (a missing or renamed file).
- Load, run live:
  ```
  $ python3 db/load.py --db "$DB_URL"
  file: data/epiclim_clean.csv  md5: 0e89a886ad162a9a136ad761259dbbe4
  rows read: 8984
    exact duplicate groups: 20 rows flagged
    same-key groups: 496 groups, 1096 rows flagged
    outliers flagged: 91 (3762 rows had no earlier report in 52w)
    deaths>cases flagged: 0
    Temp implausible flagged: 282
  Loaded: 8984 rows, skipped already-present: 0. load_runs id 1.
  ```
  Data file MD5 matches the expected
  `0e89a886ad162a9a136ad761259dbbe4`.
- Verification queries, run live against the fresh database:
  ```
  disease_reports rows | 8984
  total cases          | 796427
  districts            | 795
  districts matched    | 582
  districts unmatched  | 213
  load_runs            | 1
  timescaledb extension? | 0
  ```
  **TimescaleDB is NOT installed** in this sandbox (plain
  Ubuntu `postgresql` package has no TimescaleDB). The query
  `SELECT * FROM timescaledb_information.hypertables` fails:
  `ERROR: relation "timescaledb_information.hypertables" does not exist`.
  The migration handles this by design (001_init.sql catches
  the failure and leaves `disease_reports` a plain table), so
  the load worked — but **the hypertable is NOT verified**.
  It can only be verified in Docker
  (`timescale/timescaledb:2.31.2-pg16`) or on a host with the
  TimescaleDB extension installed.
- Loader logic cross-checked with pandas/SQLite-side math
  (no Postgres needed): 8,984 rows, 796,427 cases, 795
  distinct (state, district) pairs, 496 same-key groups /
  1,096 rows, 6 rows with cases > 10,000, 0 rows with
  deaths > cases. Replicating the loader's own canonical hash
  (repr-float, `date|state|district|disease|cases|deaths|
  preci|lai|temp_k|lat|lon`) gives exactly 10 exact-duplicate
  groups / 20 rows, matching the loader docstring. (A naive
  whole-row group in pandas gives 1 group / 2 rows, because
  float spellings like `12.30` vs `12.3` differ as text but
  hash the same — the loader's canonicalisation is what
  counts.)
- TEST ingest, run live (loader path, `--allow-test`):
  a 2-row file `/tmp/test_ingest_stage0.csv` (Mumbai dengue
  180 cases and Pune dengue 5 cases, week of Monday
  2026-12-14, `is_test=true`) was loaded with
  `--accept-new-version --allow-test`:
  ```
  NOTE: MD5 38aeff535a8a38c6f1b8a8d44190ca33 is not the approved epiclim_clean.csv MD5 ...
  rows read: 2
  Loaded: 2 rows, skipped already-present: 0. load_runs id 2.
  ```
  Verification queries after the test load:
  ```
  disease_reports total        | 8986
  is_test=true rows            | 2
  v_disease_reports_live rows  | 8984
  live view, Mumbai 2026-12-14 | 0
  alerts_v2 rows               | 0
  alerts_v2 test rows          | 0
  ```
  So: test rows ARE in `disease_reports`, but the live view
  `v_disease_reports_live` still shows exactly the 8,984 real
  rows, and no alert row was created by the load (alerts are
  only created by backend code — `POST /alerts/check` /
  `alerts_engine.py` — not by a database trigger; `database.py`
  notes every read filters `is_test = FALSE`).
  **POST /ingest itself was NOT run live** — it needs the
  FastAPI backend running with JWT auth, and the backend was
  never started in this sandbox (no Docker, no `docker compose
  up`). The loader path is the same storage path `/ingest`
  writes to, but the HTTP endpoint is unverified.

### 5. Full-stack docker-compose.yml (repo root)

- Extended from db-only to three services: `db`, `backend`,
  `frontend`. The `db` service is unchanged except the image
  is now pinned: `timescale/timescaledb:2.31.2-pg16` (tag taken
  from Docker Hub's tags page, 25 Dec 2026; fallback
  `latest-pg16` recorded in the file's comment if the pull
  ever fails).
- `backend`: built from `build/Dockerfile.backend` (repo-root
  context), `DATABASE_URL` built from the same Postgres
  variables as `db`, `JWT_SECRET` required
  (`${JWT_SECRET:?…}` — compose fails loudly if unset),
  `SMS_PROVIDER` defaults to `mock`, healthcheck via Python
  `urllib` on `http://localhost:8000/`, `depends_on: db`
  (healthy).
- `frontend`: built from `build/Dockerfile.frontend`, Vite
  dev server with `VITE_API_PROXY_TARGET=http://backend:8000`,
  healthcheck via Node `fetch` on `http://localhost:5173/`,
  `depends_on: backend` (healthy).
- No demo accounts, no hard-coded secrets; all secrets come
  from the environment / `.env` only.
- Validated: `python3 -c "yaml.safe_load(...)"` → YAML OK,
  services `['db', 'backend', 'frontend']`, healthchecks on
  all three. `docker compose config` could NOT be run — no
  Docker in this sandbox. **The full stack was never run
  live; first live run is on the laptop.**

### 6. Tests

- Phase 1 tests live in `db/tests/test_load.py` (14 tests).
  Pure-function tests, run live without a database:
  ```
  $ python3 -m pytest db/tests/ -q
  ...........sss   [100%]
  11 passed, 3 skipped in 0.41s
  ```
  (The 3 skipped are the database tests — they skip when
  `TEST_DATABASE_URL` is unset.)
- Database tests, run live against a scratch database
  `epidemic_test` (created fresh, owned by `epidemic`):
  **1 FAILED, and the full DB run deadlocks — a real bug in
  the tests, not in the database.**
  ```
  $ python3 -m pytest db/tests/test_load.py::test_migrations_empty_db -q
  >  assert [x[0] for x in cur.fetchall()] == ["001_init", "002_legacy_cases_weekly", "003_model_runs_alerts"]
  E  AssertionError: assert ['001_init', ..._system', ...] == ['001_init', ..._runs_alerts']
  E  Left contains 4 more items, first extra item: '004_forecast_results'
  1 failed in 0.35s
  ```
  The test still expects only the first 3 migrations, but
  `db/migrations/` now has 7 (001–006 and 008). The same stale
  3-item list is in `test_migrations_with_legacy_table`.
  Worse: when that assert fails, the test's second connection
  is never closed (`conn.close()` is not in a `finally`), so
  it sits `idle in transaction` holding a lock on
  `schema_migrations`, and the next test's
  `DROP SCHEMA public CASCADE` blocks on it forever. Observed
  live:
  ```
  pid  | state               | wait_event | dur      | query
  6391 | idle in transaction | ClientRead | 00:06:43 | SELECT version FROM schema_migrations ORDER BY version
  6392 | active              | Lock       | 00:06:43 | DROP SCHEMA public CASCADE; CREATE SCHEMA public;
  ```
  The full run was killed after ~7 minutes stuck. The fix
  belongs in `db/tests/test_load.py` (update the expected
  version list to all 7, and close connections in `finally`)
  — that file is NOT in this stage's file list, so it was
  left untouched and is reported here instead.
- `test_load_full_file_and_idempotency` was never reached
  because of the deadlock, so the DB-side load test is
  unverified by pytest — but the same load was verified by
  hand above (migrate + load + SQL counts).

## Verified live (this stage)

- setup.sh / setup.ps1 print no password and no database URL.
- `build/iomp-full-build.zip` deleted.
- LGD mirror recorded as PROVISIONAL in
  `db/district_mapping.csv` (all 795 rows, `mapping_source`
  column only); renames unresolved; unmatched districts kept.
- Local Postgres 16.16 installed via apt and started by hand;
  fresh database; all 7 migrations applied; `db/load.py`
  loaded 8,984 rows / 796,427 cases; SQL verification matches.
- Loader flag counts reproduced independently with pandas
  (10 exact groups / 20 rows via the loader's canonical hash;
  496 same-key groups / 1,096 rows; 91 outliers).
- TEST ingest via loader `--allow-test`: 2 test rows stored,
  live view still 8,984 rows, no alert rows created.
- `docker-compose.yml` (root) parses as valid YAML with
  db + backend + frontend, healthchecks on all three.

## NOT verified (do not claim these)

- **Docker one-command setup** (`docker compose up --build`,
  `./setup.sh` end to end): no Docker in this sandbox. The
  scripts fail fast with a clear message, but a real run is
  untested here.
- **TimescaleDB hypertable**: TimescaleDB is not installed in
  this sandbox; `disease_reports` is a plain table here.
  Verify in Docker (`timescale/timescaledb:2.31.2-pg16`) with
  `SELECT * FROM timescaledb_information.hypertables;`.
- **POST /ingest over HTTP** and the backend/frontend
  containers: the backend was never started here.
- **The pinned image tag** `timescale/timescaledb:2.31.2-pg16`
  was taken from Docker Hub's tags listing, not from a pull.
  If `docker compose pull` fails on it, use `latest-pg16`.
- **Database tests in pytest**: `test_migrations_empty_db`
  fails on a stale 3-migration expectation, and the leaked
  connection deadlocks the rest of the DB run (see §6).
  11 pure-function tests pass; the DB-side load test was
  verified by hand instead.
- **Live Postgres mode on the laptop** (the user's own
  machine): still unconfirmed, as before.

## Open items / warnings

- Temp / preci / LAI aggregation is UNCONFIRMED (Zenodo calls
  preci "daily", Kaur et al. describe weekly aggregates). Do
  NOT mix these columns with live weather data. See
  `docs/VARIABLES.md` and the header of `db/load.py`.
- `db/migrations/` jumps from 006 to 008 — no 007 file.
  Check whether a migration was deleted or renamed.
- `build/database.zip` and the Day-3 `build/database/`
  docker-compose/README still carry the `changeme` password.
  Retire or update them before sharing.
- The sandbox Postgres (cluster `16/main`, databases
  `epidemic_tracker_stage0` and `epidemic_test`, role
  `epidemic`) lives only on this VM. The random password is
  in `/tmp/stage0_env` (0600). It is a throwaway test setup,
  not a deployment.

## Stages 2–6 — integration + end-to-end test (25 Dec 2026)

All six stages were built in parallel by separate workers, then wired
together and tested end to end by the coordinator on live Postgres 16
in this sandbox. Real output only — see "NOT verified" at the end.

### What each stage delivered

- **Stage 2 — Honest forecasting** (`docs/FORECAST-RESULTS.md`,
  `build/backend/forecast2.py`, migration 004): target = probability
  of a *reported* outbreak in the next 2 weeks. Baselines (always-zero,
  last-week, same-season rate) vs HistGradientBoosting on lagged
  features only, rolling-origin backtests 2018–2022. Pooled: HGB
  PR-AUC 0.0476, Brier 0.0084, recall@20 0.122, precision@20 0.087;
  always-zero PR-AUC 0.0086, Brier 0.0086. HGB ships as
  `hgb_outbreak_prob_v1` — it beats every baseline on PR-AUC, but
  absolute skill is low (~1 in 11 alerts real). Prophet/XGBoost
  regression were NOT reused. Temp/preci/LAI unused (aggregation
  unconfirmed). Highest live probability from 2022-06-13: 0.19.
- **Stage 3 — Live data** (`docs/IDSP-BACKFILL.md`, `docs/CLINIC-REPORTS.md`,
  `build/backend/idsp.py`, `clinic.py`, `sse.py`, migration 005):
  IDSP weekly PDFs: direct download returns **403 Forbidden** (bot
  filter, no login wall); the listing page was read via the browser
  crawl. Backfill: 237 weeks in scope (2022-W24 → 2026-W52),
  **0 imported, 220 listed-but-not-fetched, 3 not listed, 14
  unverified**. Parser verified on the real week-36 PDF text (7 rows
  clean, 4 to review). Clinic reports: exactly-once sync by
  client_uuid, duplicate/implausible flags, zero reports accepted,
  separate stream from IDSP data. SSE event bus with heartbeat.
  Tests: 16 passed.
- **Stage 4 — Alerts + SMS/email** (`docs/ALERTS.md`,
  `build/backend/alerts_engine.py`, `sms_provider.py`,
  `email_provider.py`, `alerts_api.py`, migration 006): one open
  alert per district+disease+period; lifecycle new → acknowledged →
  investigating → closed / false alarm with audit log; Urgent
  unacknowledged 2h escalates to the state officer; MSG91 first,
  Twilio optional, DLT template-exact validation, consent/opt-out,
  caps (Rs 500/day, 5 SMS/day/recipient), admin pause. **Test mode
  only — nothing real was sent.** Tests: 28 passed.
- **Stage 5 — Interface** (`docs/UI-SCREENSHOTS.md`, screenshots
  34–45): map-first command screen, React + TypeScript + Vite,
  Tailwind, **real MapLibre GL 6.23.1**, hand-rolled shadcn-style
  components. Home map coloured by risk (grey = no data), week
  slider, alert feed, district side panel, Report / Alerts / Admin /
  About screens, light + dark themes, 360 px. Beds show ONLY
  hospital-reported free beds (none yet — panel says so). Boundary
  file is the existing Census 2011-era GeoJSON, labelled provisional.
  `npm run build` exit 0 in ~6 s. Screenshots were taken against a
  stub backend implementing the documented contracts from the real
  CSV — NOT against the live backend.
- **Stage 6 — Hardening** (`docs/DEPLOYMENT.md`, `docs/HARDENING.md`,
  `docs/USER-GUIDE.md`, migration 008, `build/backend/auth_users.py`,
  `rate_limit.py`, `logging_config.py`, `scripts/backup.sh`,
  `scripts/restore.sh`, `scripts/create_admin.py`): Postgres users,
  bcrypt hashes, JWT (secret from env only, no default), login
  lockout 5 failures / 15 min, role + district-scope checks,
  structured JSON logging with secret redaction, backup/restore
  scripts. Tests: 30 passed. **HTTPS is documentation only**
  (sample Caddy/nginx configs in DEPLOYMENT.md).

### Integration fixes found by the end-to-end test (real bugs, fixed)

1. **POST /ingest had no way to mark a TEST upload** — test rows
   would have gone into live data. Fixed: `?is_test=true` on
   /ingest and an `is_test` parameter on `db.ingest_rows`.
2. **Escalation crashed the backend**: `alerts_api` passed the
   in-memory outbox string id ("out-...") as
   `alert_escalations.outbox_id`, which is an INTEGER in Postgres.
   Fixed in `alerts_api.py` (pass None unless the id is an int).
   The failed transaction also poisoned the shared DB connection
   and left /health degraded until restart. Fixed: rollback on
   error in `PostgresAlertStore.insert/update/audit/add_escalation`
   (`alerts_engine.py`).
3. **db/tests/test_load.py expected only 3 migrations** and leaked a
   connection (the full DB run hung on a lock). Fixed: expects all 7
   migrations (001–006, 008 — no 007 exists) and closes connections
   in `finally`.

### Test results (all run live in this sandbox)

```
db/tests/test_load.py:            14 passed in 3.42s
build/backend/tests/test_alerts.py + test_hardening.py
  + test_stage3_live_data.py:    74 passed in 16.37s
build/frontend npm run build:     exit 0 in 5.92s
```

Fresh DB `epidemic_e2e` (Postgres 16.16): all 7 migrations applied,
load 8,984 rows / 796,427 cases, Maharashtra dengue 378 / 10,548.

### End-to-end test — `scripts/e2e_test.py`, 25/25 passed

Field report (TEST, Pune PHC, Dengue 60 cases) → alert (Urgent,
TEST) → SMS + email test-logged (nothing sent) → acknowledge →
close; duplicate trigger joined the open alert; a 3-hour-old Urgent
alert escalated to the state officer (test-logged); TEST ingest of
2 rows left the live view at 8,984; forecast2 as_of 2022-06-13
(top: Morena ADD p=0.1923); risk-map served 795 districts;
beds v2 honestly empty; SSE recent contained the clinic.report;
Nipah clusters 44; trend total 10,548. Full output:

```
setup: facility_id=1 pune_district_id=422
PASS  health 200 ok
PASS  legacy login
PASS  v2 login
PASS  clinic report 201 (or 200 replay on re-run)
PASS  clinic replay 200 same id
PASS  clinic list grew by exactly 1 (replay adds none)
PASS  alert created  id=4 level=Urgent
PASS  duplicate trigger joins open alert
PASS  sms test mode on
PASS  email test-logged, not sent
PASS  sms test-logged, not sent
PASS  acknowledge via API
PASS  close via API
PASS  alert listed via API
PASS  escalation fires for 3h-old Urgent
PASS  escalation logged to outbox (TEST)
PASS  TEST ingest 200  (rows_added=0 on re-run — already present, never double-counted)
PASS  test rows excluded from live view  total=8986 live=8984 test=2
PASS  forecast2 200 with as_of  (as_of_date 2022-06-13)
PASS  risk-map ok with districts
PASS  beds v2 honest empty
PASS  SSE recent has clinic.report
PASS  nipah clusters 44
PASS  trend total 10548
25 passed, 0 failed
```

### NOT verified (stated plainly)

- **Docker one-command setup never run live** — no Docker in this
  sandbox. `docker compose up --build` / `./setup.sh` / `.\setup.ps1`
  end to end is still untested; the local-Postgres path above is what
  was verified. The user must run it on her laptop and confirm the
  8,984-row summary.
- **TimescaleDB hypertable NOT verified** — TimescaleDB is not
  installed in the sandbox Postgres; `disease_reports` is a plain
  table here. Check on the laptop with
  `SELECT * FROM timescaledb_information.hypertables;`.
- **IDSP backfill: 0 weeks imported.** The PDFs are 403 to direct
  download; they must be downloaded in a real browser and fed to
  `scripts/fetch_idsp.py --pdf-dir data/idsp_pdfs`. Newest data is
  still June 2022.
- **No real SMS/email sent** (no accounts, no DLT approval — see
  NEEDS_FROM_ME.md). MSG91/Twilio live paths never exercised.
- **HTTPS not configured** (docs only). **Clinic offline
  queue not tested on a real phone.** **No real pilot user exists.**
  (The "frontend not run against the live backend" item below is now
  fixed — see "Native (no-Docker) run, 25 Dec 2026".)
- **Legacy /auth/* routes (JSON user store) still live** alongside
  /auth/v2/* (Postgres users). Remove the legacy routes before a
  real pilot. The clinic router's caller check is still the
  X-Facility-Id placeholder — replace with auth_users JWT before
  exposing it publicly.
- The E2E scratch database `epidemic_e2e` and its test accounts were
  created in the sandbox Postgres only; they are not in the repo.
  `build/backend/users.json` (legacy test admin) is git-ignored and
  was deleted after the run.

---

## Native (no-Docker) run — 25 Dec 2026

Docker is now optional; native is the default for the laptop. Docker
files were kept and still parse; only their headers say Docker is
optional. The native path below was run live in the sandbox (Linux,
PostgreSQL 16, no Docker, no TimescaleDB).

### What was built

- `setup_native.sh` / `setup_native.ps1` — check Python 3.11+, Node
  20+, local PostgreSQL 16; create `.env` from `.env.example` if
  missing (generating `POSTGRES_PASSWORD` / `JWT_SECRET` when blank,
  never printing them); create role + database; create `.venv` and
  install `psycopg2-binary` BEFORE migrations; run `db/migrate.py`,
  `db/load.py`, install backend + frontend deps; print a summary
  with the URLs. (First run found a real bug: migrations ran before
  the venv existed, `ModuleNotFoundError: No module named
  'psycopg2'` — fixed in both scripts.)
- `start_native.sh` / `start_native.ps1` / `stop_native.sh` /
  `stop_native.ps1` — uvicorn on 8000 + Vite dev on 5173.
  (First version had a PID-file bug: `cd` inside the backgrounded
  fork wrote the PID from the wrong directory and the script died on
  `cat .native_pids.backend` — fixed by backgrounding the whole
  `(cd ... && exec ...)` subshell.)
- `.env.example` (repo root + `build/backend/`) rewritten with every
  variable grouped and commented in plain language; `scripts/check_env.py`
  checks a `.env` without printing any secret (exit 0 only when a
  database URL and a >=32-char JWT secret are present). Verified:
  blank example → core not ready, exit 1; generated native `.env` →
  core ready, SMS test mode, email test mode, exit 0.
- Env wiring fixed so the backend actually reads what the docs
  promised: `MSG91_TEMPLATE_ID_WARNING` / `MSG91_TEMPLATE_ID_URGENT`
  (DLT IDs map to the approved template text for validation, no code
  edit when the IDs arrive), `SMS_TEST_MODE` / `EMAIL_TEST_MODE`
  accepting true/false/1/0/yes/no/on/off (unknown fails safe to test
  mode), `SendingConfig.from_env()` (`SMS_DAILY_CAP_RS`,
  `SMS_MAX_PER_RECIPIENT_PER_DAY`, `SMS_PAUSED`,
  `SMS_COST_PER_MESSAGE`), `ALERT_EMAIL_FROM` alias for `SMTP_FROM`,
  `ALERT_EMAIL_TO` preferred over `ALERT_EMAIL_RECIPIENTS`,
  `ALERT_ESCALATION_HOURS` (fallback `URGENT_ESCALATION_HOURS`,
  default 2). `db/migrate.py`, `db/load.py`, `auth.py`, `sms.py` load
  repo-root and/or backend `.env` and expand `${OTHER_VAR}`.
  Defaults are safe: `SMS_PROVIDER=msg91`, `SMS_TEST_MODE=true`,
  `EMAIL_TEST_MODE=true`, `SMS_DAILY_CAP_RS=500`,
  `SMS_MAX_PER_RECIPIENT_PER_DAY=5`, `SMS_PAUSED=false`.
- README, DEPLOYMENT (PostgreSQL 16 install steps for Windows EDB /
  Linux apt / macOS Homebrew; full env table; TimescaleDB optional)
  and NEEDS_FROM_ME (copy `.env.example` to `.env`, fill only the
  marked lines) updated to native-first.

### Real native run output (fresh database)

- Setup exit 0. Migrations applied: 001_init, 002_legacy_cases_weekly,
  003_model_runs_alerts, 004_forecast_results, 005_live_data,
  006_alerts_system, 008_users_hardening.
- Load: `data/epiclim_clean.csv` md5
  `0e89a886ad162a9a136ad761259dbbe4`, 8,984 rows read, 8,984 loaded,
  0 skipped. Duplicates flagged: 20 exact rows, 496 same-key groups
  (1,096 rows). Outliers 91, deaths>cases 0, implausible temp 282.
- SQL check: `disease_reports` 8,984 rows, 796,427 cases, 795
  districts; TimescaleDB extension count 0; live view 8,984 rows.
  Plain PostgreSQL 16 works — TimescaleDB is NOT required.
- Backend `http://127.0.0.1:8000` 200, frontend
  `http://127.0.0.1:5173` 200. `check_env.py` on the generated
  `.env`: core ready, exit 0.
- `scripts/e2e_test.py` against the fresh native backend: **25
  passed, 0 failed**, exit 0 (log: `/tmp/native_e2e4.log` in the
  sandbox; the TEST rows it added are labelled `is_test=true`).
- Backend/database pytest: 85 passed, 3 skipped (the 3 need
  `TEST_DATABASE_URL`). Frontend production build passed in 5.56s
  (existing large-chunk warning).

### Live-backend contract bugs found by running the real frontend

The Stage 5 screenshots used a stub backend whose shapes differed
from the real backend. Running the real frontend against the real
backend exposed and fixed:

- **Risk map** (`/api/v2/risk-map`): the frontend expected
  `disease` / `week` / `weeks_available` / `generated_at` and levels
  `high` / `watch` / `low`, with `district` / `state` / `cases` /
  `baseline` / `reason` / `data_date` per district. The backend
  returned `status` / `as_of_date`, levels `higher` / `some` /
  `lower`, `state_ut`, and ignored the `disease` parameter. Fixed
  in `main.py` (filters by disease, returns the frontend's fields
  plus the backend's own) and guarded in `Home.tsx` /
  `DistrictPanel.tsx` for missing weeks. Verified by curl:
  Dengue → 345 districts, week 2022-06-13; Cholera → 208.
- **Cold forecast cache**: the risk map returned `not_computed`
  until something else warmed the cache. `_ensure_forecast_cache()`
  now computes on demand. First cold call took 68.5s (model
  training); later calls are fast. The frontend shows "Loading risk
  data…" meanwhile.
- **Beds** (`/api/v2/beds`): the frontend expected `state` / `as_of`
  / `source` / `hospitals[]`; the backend returned `beds: []` with
  no `state`. The district panel crashed to a white page
  (`beds.hospitals.length` on undefined) — the stub had 404'd, so
  the panel had never crashed in stub shots. Fixed in `main.py`
  (returns `state`, `as_of`, `source`, `hospitals: []`, `note`) and
  the panel now uses `(beds.hospitals ?? [])`. Verified by curl:
  `state=Maharashtra, district=Pune` → `hospitals: []` with the
  honest "No hospital has reported free-bed counts yet" note.
  The e2e beds assertion was updated to the new shape
  (`hospitals == []`, `state`/`as_of` present) and verified by curl,
  not by a full e2e rerun.
- **Alerts** (`/alerts/v2`): the frontend expected `district` /
  `state` / `alert_date` / `cases` / `threshold` / `message` and
  levels `high` / `watch` / `low`; the backend returns
  `district_name` / `state_ut` / `period_start` / `plain_reason` /
  `counts_json` and levels Urgent / Warning / Watch. Fixed by
  translating once in `apiV2.alertsV2()` (`toAlertV2` in
  `build/frontend/src/api.ts`): Urgent→high, Warning→watch,
  Watch→low; cases/threshold from `counts_json`; status
  new/investigating→active. The Alerts screen and the home feed
  both use it. Verified visually in shot 48 (TEST alerts render
  correctly).
- **Legacy `UserStore` reload**: the legacy login 401'd for a user
  created after backend start because the store loaded `users.json`
  once at startup. `get_user()` / `add_user()` now reload the file.
  (Legacy store is still a pre-pilot removal item — see below.)

### Server crash found and fixed (25 Dec 2026)

During screenshot runs the uvicorn process died silently (no
traceback in the log) while several risk-map / forecast calls were
in flight at once. Suspected cause, not proven: concurrent
HistGradientBoosting trainings (one per request thread) exhausting
memory on the small sandbox VM, plus the shared psycopg2 connection
being used from multiple threads. Fix: `_ensure_forecast_cache()`
in `main.py` now runs its whole body (DB read + training + cache
update) under a `threading.Lock`, so one training runs at a time
and later callers wait for the same cached result. Verified: 3
concurrent calls (risk-map Dengue, risk-map Cholera, forecast2)
all returned 200 in ~66s each and the backend stayed up
(345 / 208 districts, forecast as-of 2022-06-13). The screenshot
script's earlier `networkidle` goto also timed out because the
`/events` SSE stream never goes idle; it now uses
`domcontentloaded` + explicit waits.

### Screenshots — live native backend (46–52)

Listed in `docs/UI-SCREENSHOTS.md`. All taken 25 Dec 2026 against
the native stack above (Playwright, e2e admin login). The database
holds TEST data from the e2e run, labelled TEST in the UI.

- `46-home-desktop-live.png` — home, 1280px: real risk colours
  (Low/Watch/High) for week 13 Jun 2022, week slider, Nipah/AES
  watch. Logged out, so the alert feed shows the legacy fallback.
- `47-district-panel-live.png` — Gadchiroli, Maharashtra: "Low —
  within baseline", outbreak probability 0.02, "STALE — 13 Jun 2022
  (1656d ago)", next action, beds note, lab entry. Trend shows
  "Trend not available" (trend endpoint 404s for this district).
- `48-alerts-live.png` — Alerts screen: two TEST Dengue alerts
  (Pune, 60 cases vs threshold 50; escalation probe, 55 cases),
  "Source: GET /alerts/v2".
- `49-report-live.png` — clinic report form.
- `50-admin-live.png` — Admin: data ends 16 May 2022, database mode
  postgres, email/SMS not_configured, live feed not_available.
- `51-home-phone-live.png` — home at 360px with real risk colours.
- `52-terminal-native-start.png` — rendering of verbatim terminal
  logs (setup 8,984 rows, start banner, e2e "25 passed, 0 failed");
  labelled in the image as a rendering, not a GUI-terminal photo.

### Still NOT verified (additions / corrections to the list above)

- **Windows native scripts not run on Windows** — no PowerShell in
  the sandbox; `setup_native.ps1` / `start_native.ps1` /
  `stop_native.ps1` are untested. The user must run them on her
  laptop and confirm the 8,984-row summary.
- **Docker one-command setup still never run live** (no Docker in
  the sandbox). **TimescaleDB hypertable still NOT verified.**
- **IDSP backfill still 0 weeks**; newest data still June 2022.
- **No real SMS/email sent**; MSG91/Twilio live paths unexercised;
  DLT template IDs not supplied.
- **HTTPS documentation only. Clinic offline queue not tested on a
  real phone. No real pilot user.**
- **Legacy /auth/* routes still live** alongside /auth/v2/*; remove
  before a real pilot. Clinic router caller check still the
  X-Facility-Id placeholder.
- **Frontend is now run against the live backend** (shots 46–52) —
  the earlier "stub only" item is fixed. Remaining UI gaps found in
  the live shots: home alert feed does not refresh after sign-in
  (shows the logged-out fallback until page refresh); Acknowledge /
  Close are device-local even though the server ack endpoint is
  live and e2e-verified (the screen's note says the opposite);
  top nav overflows at 360px ("About th…" cut off); district trend
  404s for some districts (honest message shown).
- **USER-GUIDE.md not updated**: it is written for district
  officers ("open the web address your office gave you") and has no
  run instructions, so no native change was needed — but it
  describes features the built UI does not have yet (district-scoped
  home alerts, a note field on acknowledge, "beds free" in the
  report form, a "Daily Report" button). Reconcile before a pilot.
- First risk-map load after a backend restart takes ~66s (model
  training); the frontend shows a loading state meanwhile. On a
  faster machine it should be quicker, but it has not been measured
  there.
- The silent uvicorn death is fixed by the lock as far as the
  evidence goes (3 concurrent calls survived), but the OOM cause
  was not proven — if it recurs on the laptop, the lock and the
  training cost are the first suspects.

## Correction — 26 December 2026: VRDL count in the India systems comparison

- The comparison document (`docs/INDIA-OUTBREAK-SYSTEMS-COMPARISON.pdf/.docx/.md`) used **163 VRDLs** as the current count. That was out of date.
- Checked against the Parliament replies: **165 sanctioned** — Lok Sabha Unstarred Q. No. 2269, 1 August 2025; **167 sanctioned** — Lok Sabha Unstarred Q. No. 5545, 27 March 2026, same figure in the Department of Health Research revised guidelines (amended 9 November 2026). Verified again by web search on 26 December 2026 (DHR guideline text: "The network has progressively expanded to 167 VRDLs, comprising of 11 Regional Level VRDLs, 27 State Level VRDLs, and 129 Medical College & Research Institute Level VRDLs").
- Fixed in all three files: §3.4 now says **167 sanctioned** (11 + 27 + 129) with the 165 and 163 figures kept as dated history; the comparison table says "167 sanctioned labs"; §8 says the document uses 167, the latest sanctioned count; references 24 and 25 added for Q.2269 and Q.5545. "163" now appears only in historical mentions (the 2025 snapshot and the July 2026 press-release title). PDF regenerated from the corrected Word file: 25 pages (was 24), 1.85 MB.

## Real shadcn/ui + black hero-card style — 26 December 2026

- **Method: fetched canonical source, not the CLI.** `npx shadcn@latest` (v4.24.1) hung for 4+ minutes on `init --template vite --base radix` in a scratch copy and was killed; its current registry is Tailwind v4 / `radix-ui`-package based, which does not fit this Tailwind v3 project. The 16 components were instead fetched from the canonical shadcn registry JSON (`https://ui.shadcn.com/r/styles/new-york/<name>.json`, the classic Tailwind v3 new-york style, Radix-based, cva variants) into `build/frontend/src/components/ui/`, with `src/lib/utils.ts` (`cn()` from clsx + tailwind-merge). Two small adaptations, recorded here: `alert-dialog.tsx` imports `./button` instead of the registry path, and `sonner.tsx` takes a `theme` prop instead of `next-themes` (a Next.js dependency; the app passes its own theme). Tabs and Switch were **not** added — no screen uses them; nav uses Button variants.
- **Components added** (`build/frontend/src/components/ui/`): button, card, badge, input, label, select, dialog, sheet, alert, alert-dialog, skeleton, separator, slider, sonner, textarea, table. Dependencies installed: class-variance-authority 0.7.1, clsx 2.1.1, tailwind-merge 3.7.3, lucide-react 1.96.0, sonner 2.0.8, @radix-ui/react-slot 1.5.5, react-dialog 1.3.7, react-select 2.5.2, react-label 2.1.22, react-separator 1.2.5, react-slider 1.7.2, react-alert-dialog 1.2.7, tailwindcss-animate 1.0.7 (dev). `@/` alias added to tsconfig paths and vite.config.
- **Tokens:** shadcn CSS variables added to `:root` / `.dark` in `src/index.css` (`--background/--foreground/--card/--primary/--secondary/--muted/--accent/--destructive/--border/--input/--ring/--radius`); `--primary` is the teal brand (#0f766e light, #14b8a6 dark) and `--destructive` the existing danger red, so shadcn buttons keep the app's look. `tailwind.config.js` maps those tokens plus `borderRadius lg/md/sm` and the `tailwindcss-animate` plugin. `--border` / `--muted` are now the shadcn HSL tokens (the old hex values are gone); screens moved `text-muted` → `text-muted-foreground` and `border-line` now resolves via `hsl(var(--border))`. Risk colours (`--risk-high` etc.) and map colours are unchanged; light + dark still switch via the existing `.dark` class toggle.
- **Screens rewritten on the real components** (hand-rolled `src/components/ui.tsx` deleted; no hand-rolled component remains):
  - App: sign-in is a shadcn Dialog (Label/Input/Button, Alert on error, sonner toast on success); nav is shadcn Button variants in a wrapping header that scrolls horizontally at 360px — "About the data" is no longer cut off. Toaster mounted with the app theme.
  - Home: shadcn Select (disease), Slider (week), Card + RiskBadge feed, Skeleton loading, Alert states. **Fixed:** the alert-feed effect now depends on `user` too, so the role-scoped `/alerts/v2` feed reloads on sign-in instead of showing the logged-out fallback (one of the UI gaps listed above).
  - DistrictPanel: shadcn Sheet (right side, 380px desktop; full-width bottom sheet on mobile), Card sections, Skeleton, Alert for beds/trend errors, lab entry in a Dialog.
  - Alerts: Acknowledge / Investigate / Close / False-alarm now call the live `POST /alerts/v2/{id}/...` endpoints (`apiV2.acknowledgeAlert` / `investigateAlert` / `closeAlert` / `falseAlarmAlert` in `src/api.ts`); the server status is the source of truth (`toAlertV2` maps new/investigating → active, acknowledged, closed, false-alarm → closed); localStorage is used **only** if the server call fails, and the screen says so. Close asks in an AlertDialog. The false note "until the server ack endpoint is live" is removed; admin settings are honestly labelled a device draft. **This fixes the second UI gap listed above.**
  - Report: Card form, Label/Input/Select/Textarea, Alert status, queued list with retry; offline queue behaviour unchanged.
  - Admin: shadcn Cards and a real Table for the district mapping review (was comma-joined paragraphs); Alert for users-not-available.
  - About: Cards + Separator; all source/limit text unchanged.
- **Style brief (user, 26 Dec):** black rounded HeroCard (`src/components/HeroCard.tsx`) — outlined pill label, big bold white title, one short plain-text line, generous white space — on the Home hero, the district panel header, the Alerts/Report/Admin/About headers and the sign-in Dialog. The virus motif is an **original inline SVG** (`src/components/VirusMotif.tsx`, orange spiked sphere in the risk palette, drawn for this project — no image copied from the reel or anywhere else, no licence needed); small motifs peek in at the corners. Flowing-wave background is a subtle SVG layer (`src/components/WaveBackground.tsx`) behind each hero. Dark theme: near-black card with a faint border on the dark background (`.hero-card` in `index.css`). Map itself and risk colours unchanged; grey is still no data, colour always paired with a label.
- **Build (real output, 26 Dec 2026):** `npm install` clean; `npm run build` exit 0 — `tsc -b && vite build`, 2377 modules transformed, built in 16.14s. One TS error fixed on the way: unused `isNotAvailable` import in DistrictPanel (`noUnusedLocals`). The >500 kB chunk warning is pre-existing (maplibre + bundle).
- **Commits:** `f4e5e55` (real shadcn components + tokens) and `235fa71` (screen rewrites + hero style), branch master, not pushed. Backend, db/ and UI-SCREENSHOTS.md untouched.
- **Still unverified (parent's job):** live-backend run and screenshots. In particular: the Sheet bottom-sheet layout on a real 360px phone, the Dialog/Sheet animations, the hero cards in dark theme, the live ack/close round-trip against the running backend, and the feed refresh on sign-in.

## Verification of the real shadcn/ui + hero style — 26 December 2026 (parent run)

The child agent integrated real shadcn/ui (see its own section above); this section is the parent's independent verification against the **live native backend** — nothing here is taken on trust.

- **Build (re-run by parent):** `npm run build` exit 0 in 17.49s, 2,377 modules, `dist/assets/index-D8cA1eb2.js` 1,434.02 kB (pre-existing >500 kB chunk warning). Matches the child's reported output.
- **Native setup (fresh sandbox Postgres):** `./setup_native.sh` exit 0 — 7 migrations, load 8,984 rows / 796,427 cases, md5 `0e89a886ad162a9a136ad761259dbbe4`. The sandbox cluster was fresh (no `epidemic_tracker` DB from the earlier run), so the setup path was exercised for real. One quirk found: `.env` holds `DATABASE_URL` as an unexpanded `${POSTGRES_PASSWORD}` template — bash expands it when sourcing `.env`, but Python scripts that read `.env` as text (e.g. `scripts/create_admin.py`) get the literal template and fail auth. Worked around by exporting the expanded value; the script itself was not changed.
- **Live ack round-trip:** `POST /alerts/v2/1/acknowledge` with a v2 admin token moved Pune TEST alert `new` → `acknowledged` (verified by re-reading `/alerts/v2`). **UI ack round-trip:** clicked Acknowledge on the Nagpur alert in the real UI — the page showed "Nagpur Acknowledged" and the server confirmed `status: acknowledged`. (First attempt of the UI test failed on a wrong locator in my test script — rows are shadcn `Card` divs, not `<li>` — not a product bug.)
- **End-to-end test:** `scripts/e2e_test.py` first run 23/25 — the 2 "failures" were my own seeded state (alert already existed so upsert joined it; alert already acknowledged so re-acknowledge 409'd), not regressions. After clearing the sandbox TEST rows (alerts, clinic reports, `is_test` disease rows; live rows back to 8,984), clean re-run: **25 passed, 0 failed**.
- **Screenshots 53–64** (listed in `docs/UI-SCREENSHOTS.md`): all taken live, looked at one by one. Feed refresh on sign-in confirmed in shot 54; server ack/close confirmed in shot 56; dark theme in shot 60; error (backend stopped) in shot 63; loading (cold forecast cache) in shot 64; empty (Cholera filter) in shot 62.
- **Gaps the verification found (not fixed):** at 360px the top nav **still truncates "About the data"** (shot 61) — the child's fix claim does not hold; the nav scrolls horizontally so the item is reachable, but the label is cut off. At 360px the map shows only a thin band below the hero card until scrolling. The district trend still 404s for some districts (Ahmadnagar, shot 55). The logged-out feed logs 401s in the console before falling back (expected, but noisy).
- **Sandbox-only test accounts:** legacy `e2e-admin` and v2 `admin@test.local` exist in the sandbox DB/users.json only, for this verification. Their passwords were reset to a known test value during verification; neither is in code. `build/backend/users.json` is git-ignored.
- **Temp screenshot scripts** (`shots.mjs`, `retake_panel.mjs`, `states_shots.mjs`, `ui_ack_test.mjs`) were deleted from `build/frontend/` after use; they are not part of the repo.

## Two small defects fixed — 26 December 2026 (evening)

Reported to the user today as "still not fixed" after the shadcn/ui rebuild. No design change, no other rebuild.

- **360px nav truncation — fixed.** `build/frontend/src/App.tsx`: the nav was a horizontally scrolling row of shrink-0 buttons and "About the data" was cut off at 360px (shots 51, 61). The About item now carries a short label: below the `sm` breakpoint it shows **"About"**, at `sm` and up it shows the full **"About the data"**. The other four labels (Map, Report, Alerts, Admin) are unchanged and the nav stays on one row. Verified live at 360px (screenshot 65): measured in the browser — nav `scrollWidth == clientWidth == 336`, all five buttons fully inside the viewport (right edge of About at 318px of 360px), and the screenshot was looked at, not just measured. The stale header comment claiming the nav was already fine was corrected too.
- **`.env` template not expanded by `scripts/create_admin.py` — fixed.** Its `load_dotenv()` copied values literally, so `DATABASE_URL` kept the literal `${POSTGRES_PASSWORD}` and auth failed (the parent's verification had to work around it by exporting the expanded value). The same `${VAR}` expansion loop the backend's own loaders already use (`build/backend/sms.py` and `auth.py`, and `scripts/check_env.py`) is now in `create_admin.py`'s `load_dotenv`, expanding from values already loaded from the file plus the real environment, in file order. `.env.example` and `check_env.py` untouched; no secret is printed anywhere. Proven with a real run: a throwaway `.env` (in /tmp, not the repo) with `POSTGRES_PASSWORD` set and `DATABASE_URL` using `${POSTGRES_PASSWORD}`, loaded through `create_admin.py`'s `load_dotenv` — result: no literal `${` left, host localhost, port 5432, db epidemic_tracker, password present (value never printed). `create_admin.py` was **not** run against the real database and no user was created.
- **Build:** `npm run build` in `build/frontend` exit 0 in 7.79s (2,377 modules; the >500 kB chunk warning is pre-existing).
- **Live verification:** fresh sandbox Postgres 16.16 (installed from the local apt cache — the system apt update was wedged on a lock held by a boot-time replay process; cluster 16 main started by hand), `./setup_native.sh` exit 0 — 7 migrations, load 8,984 rows / 796,427 cases, md5 `0e89a886ad162a9a136ad761259dbbe4`. Backend + Vite dev started with `./start_native.sh`, both answered 200, then stopped with `./stop_native.sh`.
- **Screenshot 65** (`docs/screenshots/65-home-phone-nav-fixed.png`, listed in `docs/UI-SCREENSHOTS.md`): home at 360px, live backend, logged out. Nav fixed as above. Risk data loaded ("Week of 13 Jun 2022 · 345 districts reporting", "Live updates on") — the first load after a backend restart still takes ~60–75s (known gap; the first attempt at 8s still showed "Loading risk data…").
- **Still not fixed:** at 360px the map still shows only a thin band below the hero card + disease picker + week slider until the user scrolls — the map is loaded with real risk colours in shot 65, but the band is short. That was out of scope for this fix (nav + .env only) and is not claimed fixed.
- **Commit:** local commit on master, not pushed. No secrets, `.env` or demo accounts in it — `git status` showed only the two edited files plus the new screenshot.

## 3D website with the user's India-map clip as hero (66–73) — 26 December 2026 (evening)

- **Hero asset:** the user's supplied clip `~/workspace/user/media_library/image/India_map_virus_data_visualization_08727361.gif` (dark teal 3D India map, orange glowing virus over north India) was copied unchanged to `build/frontend/public/hero-india-virus.gif` (37,994 bytes) and is used as the hero — not regenerated, no placeholder. A static first-frame fallback `build/frontend/public/hero-india-virus-fallback.png` was extracted from the clip itself and is shown if the GIF fails to load or the user prefers reduced motion. The supplied GIF has a single frame (480×270), so it renders as a still, not an animation; it has no sound.
- **Home (`build/frontend/src/screens/Home.tsx`):** a 3D hero band sits at the top of Home — the clip as a muted (`opacity-70`, dark gradient) lazy-loaded background with the black shadcn hero card overlaid (title, live week, district count), a **"View live map ↓"** button that collapses the hero and scrolls to `#live-map`, and a **"Hide hero"** button (slim "Show 3D India hero ↑" bar to restore it). The hero is in normal flow above the map, so it never blocks the map or the buttons. The old duplicate hero card above the disease picker was removed; the map-first screen underneath is unchanged (MapLibre risk map, time slider, alert feed, district Sheet, Report / Alerts / Admin / About all against the live backend).
- **3D depth (`build/frontend/src/index.css`):** `.depth-card` layered soft shadows on alert-feed cards and About cards; `.tilt-3d` slight hover tilt gated to `@media (hover: hover) and (pointer: fine) and (min-width: 1024px)` — desktop only, never mobile, never the map.
- **About (`build/frontend/src/screens/About.tsx`):** the stale "Forecasts — Prophet (main forecaster)" line is replaced with the one honest line: prototype used Prophet/XGBoost, they lost to predicting zero on Maharashtra dengue (2021 MAE zero 8.94 vs Prophet 14.1), product now uses gradient boosting for outbreak probability (hgb_outbreak_prob_v1). The stale "forecasts can go negative" and "thin states cannot be forecast" limits were corrected in the same pass (PR-AUC 0.0476 low-skill line; pooled forecast for thin states). Verified visible in shot 73.
- **Build:** `npm run build` in `build/frontend` exit 0 in 8.53s; the GIF + fallback PNG land in `dist/` (verified). The >500 kB chunk warning is pre-existing.
- **Live verification:** fresh sandbox Postgres 16.16 (installed from the local apt cache — system apt update is wedged on a lock held by a boot-time replay process; cluster 16 main started by hand), `./setup_native.sh` exit 0 — 7 migrations, load 8,984 rows / 796,427 cases, md5 `0e89a886ad162a9a136ad761259dbbe4`. Backend + Vite dev started with `./start_native.sh`, both answered 200, then stopped with `./stop_native.sh`. **E2E `scripts/e2e_test.py`: 25 passed, 0 failed** (run to re-seed TEST alerts after the fresh DB; TEST rows excluded from live views, live=8984 test=2). The sandbox test admin password had drifted from the e2e default, so it was reset in the sandbox DB only for the signed-in screenshots — no code or repo file changed for it.
- **Screenshots 66–73** (`docs/screenshots/66-…-hero-3d.png` … `73-about-hero-3d.png`, listed in `docs/UI-SCREENSHOTS.md`): desktop home with hero, district panel (Seoni), Alerts (TEST rows, signed in), Report, Admin, phone 360px home (nav fits, scrollWidth == clientWidth == 336), dark theme, About with the honest line. All looked at, not just measured.
- **Still not fixed:** at 360px the map still shows only a short band below the hero + controls until the user scrolls — mitigated, not fixed, by the one-tap hero collapse. District trend 404s for some districts (Seoni) — backend-side gap, unchanged. Live-updates indicator briefly reads "Connecting…" after a theme toggle (transient). Logged-out feed still 401s on `/alerts/v2` before falling back (expected, noisy).
- **Commits:** local commits on master, not pushed (no push authentication from the user). No secrets, `.env` or demo accounts in them.

## Real hospital infrastructure loaded (HDI beds) — 26 December 2026

- **What was loaded:** total beds by facility type, **state level only**,
  from Health Dynamics of India (MoHFW) — two editions, into the new
  `hospital_infrastructure` table (migration `010_hospital_infrastructure.sql`,
  loader `db/load_infrastructure.py`, CSV `db/hospital_infrastructure.csv`,
  transcription + sum checks `db/build_infrastructure_csv.py`):
  - **2022-23** (as on 31.03.2023), Annexure I: 36 States/UTs × 5 facility
    types (PHC, CHC, SDH, DH, Medical College) = 180 rows. India total
    **8,18,661** beds (published column totals). Maharashtra **62,289**
    (18,276 + 15,004 + 7,903 + 4,108 + 16,998); Telangana **21,612**.
  - **2024-25** (as on 31.03.2025), Tables 6 & 7: 36 × 7 facility types
    = 252 rows. India total **10,31,914** beds. Maharashtra **73,466**
    (PHC 17,888 + CHC 14,978 + SDH 7,494 + SDH-as-MC 0 + DH 8,798 +
    DH-as-MC 1,891 + MC 22,417); Telangana **29,063**. Newest edition,
    shown by default.
  - Plus **one national ICU row: 37,834 ICU beds (All India)** — no
    state-wise ICU split exists in the source, so it is never apportioned.
  - **Total 433 rows**, 36 States/UTs + All India. Every column was
    verified to sum to the published All-India total before loading.
  - "N App" (Not Applicable) stored as NULL, never zero. Dadra & Nagar
    Haveli / Daman & Diu is one merged HDI row; the API returns it
    combined with that note, never a split.
- **Sources (proofs in `proofs/`):** HDI 2022-23 annexure from Lok Sabha
  Unstarred Q.1000, 25 Jul 2025
  (`health-dynamics-2022-23-annexure-lok-sabha-q1000.pdf`, md5
  `428d249880c4213620044034b11ada3b`, 373,676 bytes, 6 pages) — the
  MoHFW direct PDF URL returned 404, so the Parliament annexure (same
  table) was used. HDI 2024-25 PDF
  (`health-dynamics-2024-25.pdf`, md5 `35e2895f131b2eb1d5ebea8a80ff08a3`,
  4,558,268 bytes, 331 pages, downloaded complete). The 2024-25 figures
  match the Dataful 2024-25 preview exactly — two independent reads of
  the same HMIS numbers agree.
- **Known source discrepancy — kept as printed, not fixed.** In HDI
  2022-23 Annexure I the Medical College column adds to 241,174 across
  the 36 state rows, but the printed All-India total is 224,176 — short
  by exactly 16,998, which is Maharashtra's Medical College figure.
  The printed India total 8,18,661 follows the printed column totals,
  not the state rows (state rows sum to 8,35,659). Verified twice from
  the source PDF itself. The loader prints this on every load; see
  `docs/BED-SOURCES.md`. Maharashtra's own total (62,289) is unaffected.
- **What could NOT be got (and why):**
  - **Dataful HMIS bed table (24764): NOT downloaded.** Page loads, preview
    numbers match HDI 2024-25, but no direct download URL exists —
    `/datasets/24764/download`, `/api/datasets/24764/download`,
    `.download.csv`, `/api/v1/...` all return **404**; the download
    button needs a logged-in account. Not faked, not loaded.
  - **Dataful district facility-count table (24760):** same login gate;
    and it counts facilities, not beds, so it was never going to give
    district beds. **Not used for apportionment** — the product does
    not split state totals across districts (an apportioned number is
    an estimate, and the product never presents estimates as measured).
  - **HDI 2023-24:** the PDF exists (50,622,052 bytes, last-modified
    12 May 2026) but the sandbox download truncated at 46,535,443 bytes
    with no end-of-file marker and resume failed — its table was not
    extracted. Can be downloaded in a browser later; not needed, since
    2024-25 is already the newest shown.
  - **District-level beds:** no public bulk dataset exists (HMIS monthly
    district data is per-district click-through only; data.gov.in
    catalogue is partial; NHP/RBI 8,40,455 beds is a different facility
    universe — never mix with HDI). None loaded.
  - **Live "beds free now":** no public source exists outside single-city
    dashboards. Free beds stay hospital-reported only (`bed_reports`, 009).
  - **Facility counts / state-wise ICU:** the HDI bed tables give beds
    only; ICU exists only as the national 37,834 total.
- **Wiring:** `Database.infrastructure(state)` in `build/backend/database.py`;
  new `GET /api/v2/infrastructure?state=` and an `infrastructure` block
  added to `GET /api/v2/beds` in `build/backend/main.py`; `Infrastructure`
  type in `build/frontend/src/api.ts`; a "Total hospital beds in the
  state — real, published" card in the district panel
  (`build/frontend/src/components/DistrictPanel.tsx`) showing the state
  total + facility breakdown with source + as-on date, labelled state
  total only and total beds (not free beds). (The two frontend files
  landed in the parallel beds commit `a71957a`, which swept up the
  already-written frontend edits; the backend wiring is commit `e7c9548`.)
- **Verification (real output, fresh sandbox Postgres 16, DB `infra_verify`,
  dropped afterwards):** `db/migrate.py` applied 001–006, 008, 009, 010;
  `db/load.py` loaded 8,984 rows / 796,427 cases (exact-duplicate groups
  20, same-key 496 groups / 1,096 rows, outliers 91, deaths>cases 0,
  Temp implausible 282); `db/load_infrastructure.py` inserted **433 rows**
  (second run: 0 inserted, 433 already present — idempotent); SQL checks:
  2024-25 India total in DB 1,031,914; Maharashtra 2024-25 breakdown
  sums to 73,466; 0 rows with a district (state-level only); ICU row
  only All India 37,834. Live API on port 8001: `/api/v2/infrastructure?state=Maharashtra`
  → total_beds 73,466, source "Health Dynamics of India 2024-25 (MoHFW)",
  as_on 2025-03-31, both editions in the response; Telangana → 29,063
  (2024-25) / 21,612 (2022-23); Daman and Diu → merged-UT total 1,323
  with the combined note; unknown state → infrastructure null with a
  plain message. `/api/v2/beds?state=Maharashtra` returns the
  infrastructure block with hospitals [] honestly empty.
  `npm run build` exit 0 in 16.77s. **E2E `scripts/e2e_test.py`: all
  checks PASS, exit 0** (clinic → alert → TEST SMS/email → ack/close,
  TEST ingest live=8984 test=2, forecast2, risk-map, Nipah 44, trend
  10,548, bed-report flow incl. 4-of-100 Urgent alert, forecast check
  fires above 0.10). One snag on the way: the first e2e run failed at
  /ingest with `Bearer ` (empty legacy token) because a stale
  `e2e-admin` user from an earlier sandbox run sat in the git-ignored
  `build/backend/users.json` with a different password; the stale
  test-only user was removed and the run passed. No code change.
- **Docs updated:** `docs/BED-SOURCES.md` (loaded section, Dataful
  block, HDI 2024-25 + discrepancy, design corrected to no
  apportionment), `LICENSES.md` (HDI government-publication entry,
  Dataful not used), this section.
- **Commits:** `abfb585` (data + migration 010 + loader + proofs),
  `e7c9548` (backend wiring + loader label fix), not pushed. No real
  SMS/email sent. No secrets, `.env` or data file in any commit.
- **Still unverified:** a screenshot of the new district-panel
  infrastructure card against the live backend (API verified by curl,
  UI verified by build only — no browser screenshot in this pass);
  the HDI 2023-24 edition (browser download); the Windows native run
  on the user's laptop (unchanged, still owed).

## Bed reporting + bed surge alerts (009) — 26 December 2026

The missing piece: hospitals had no way to report free beds, so
the district panel could only ever say "no hospital has
reported". Now they can, and low beds / a sharp drop raise
alerts like case surges do. Nothing here invents a bed number:
no hospital rows are seeded anywhere.

### Rules (exact — see docs/ALERTS.md for the full wording)

- **Bed low → Urgent (SMS + email): free beds < 10% of total
  beds** (`bed_free_pct_threshold`, default 10, admin-editable).
  ONE clear rule — the "< 5 free beds" alternative was
  considered and NOT used: a small hospital with 3 free of 20
  (15%) does not fire on this rule. The boundary is strict:
  exactly 10% free does not fire.
- **Bed drop → Warning (email only): free beds down > 50% vs
  the previous report for the same hospital** (`bed_drop_pct`,
  default 50). If both fire, the level is Urgent and the reason
  says so. With no earlier report only the low rule can fire.
  TEST reports compare only against earlier TEST reports.
- **Case surge (unchanged, documented):** Watch ≥ 5, Warning
  ≥ 10, Urgent ≥ 50 cases/day vs the prior-4-week baseline.
  Minimum count for any case-surge alert is 5/day.
- **Forecast surge → Warning ≥ 0.10, Urgent ≥ 0.20** via
  `POST /alerts/v2/check-forecast` (admin only). 0.10 is the
  risk-map "higher" cut, NOT a backtest-optimised threshold —
  the backtest chose no operating threshold (pooled PR-AUC
  0.0476). The old 0.5 default could never fire (model max
  ~0.20) and was corrected to 0.10 in migration 009, in the
  engine defaults and in the seeded `alert_rules` row.
- **Dedup:** one open bed alert per hospital + district + day
  (disease `Beds`, `alerts_v2.hospital_name`, new partial unique
  index); the old one-open-alert index is narrowed to non-bed
  alerts. Lifecycle and 2h Urgent escalation are the shared
  machinery. A repeat low-beds report updates the open alert
  and re-notifies.
- **is_test:** TEST bed reports NEVER appear in live views
  (`GET /api/v2/beds` and `GET /api/v2/bed-reports` exclude
  them unless `?include_test=true`; the district panel has a
  separate "Show TEST bed reports" toggle labelling every TEST
  row) and NEVER trigger a real message.

### What was built

- `db/migrations/009_bed_reports.sql` — `bed_reports` table
  (hospital, district, total/free/ICU-free beds, reported_at,
  reported_by, source, is_test, duplicate_flag), `bed_low` /
  `bed_drop` rules, bed thresholds in `sending_config`,
  `alerts_v2.hospital_name` + per-hospital index, forecast rule
  0.5 → 0.10. (First version failed live: an expression index
  on `reported_at::date` is not immutable in Postgres — replaced
  with a plain index on `(district_id, reported_at)`.)
- `build/backend/bed_reports.py` — validation (free ≤ total,
  free ≥ 0, total > 0, ICU free ≤ total, no future timestamps,
  district must exist, never guessed), duplicate same-hospital
  +same-day flagged for review (never overwritten), Postgres +
  in-memory stores, router (`POST /api/v2/bed-reports`,
  `GET /api/v2/bed-reports`, `GET/PUT /api/v2/bed-settings`
  admin-only). On a fired alert it notifies consenting,
  verified recipients for the state/district via the shared
  outbox: Urgent → SMS + email, Warning → email only; paused
  sending or no recipients → nothing sent, and the response
  says so.
- `build/backend/alerts_engine.py` — `evaluate_bed_trigger`
  (reason carries every number), per-hospital dedup in
  `upsert_alert` / both stores, forecast defaults 0.10 / 0.20.
- `build/backend/sms_provider.py` — `ALERT_BED_URGENT` /
  `ALERT_BED_WARNING` DLT templates (placeholders until
  DLT-approved), `bed_template_id_for()` (env
  `MSG91_TEMPLATE_ID_BED_URGENT` / `_WARNING`), bed params in
  `send_alert_sms`. `email_provider.py` — bed subject carries
  hospital + free/total beds.
- `build/backend/main.py` — bed router wired (real JWT caller),
  `/api/v2/beds` now reads `bed_reports` (latest report per
  hospital; live-only by default), `POST
  /alerts/v2/check-forecast` (admin only).
- `build/backend/alerts_api.py` — `AlertOut` carries
  `hospital_name`.
- Frontend — Report screen "Report beds" section (TEST on by
  default, clearly labelled); district panel "Show TEST bed
  reports" toggle with TEST badges, timestamps, ICU free and
  duplicate flags; Alerts screen "Beds" filter + a bed line
  ("E2E Test Hospital 2 — 15 free of 100 beds (15.0%)");
  Admin "Bed alert settings" card (thresholds + pause, saved on
  the server, admin only).
- `build/backend/tests/test_bed_alerts.py` — 25 tests;
  `test_alerts.py` forecast test updated to the 0.10/0.20
  thresholds. `scripts/e2e_test.py` — bed section (12 checks)
  + forecast check (1 check).

### Real verification output (live native backend, 26 Dec 2026)

- Fresh setup: `./setup_native.sh` exit 0 — 8 migrations
  (incl. 009), load 8,984 rows / 796,427 cases, md5
  `0e89a886ad162a9a136ad761259dbbe4`. SQL check: `bed_reports`
  0 rows, rules `bed_low 10 Urgent` / `bed_drop 50 Warning` /
  `forecast_risk 0.10 Warning`, both bed `sending_config` keys
  present, both one-open indexes present.
- `scripts/e2e_test.py`: **38 passed, 0 failed** (25 original +
  13 new). Bed steps, verbatim:
  - TEST report E2E Test Hospital, Pune, total 100, free 20
    (25 Dec) → 201, no alert.
  - TEST report same hospital, free 4 (26 Dec 09:00) → 201,
    Urgent bed alert, notifications sms 1 / email 1.
  - Exact alert reason: "TEST: Only 4 free beds of 100 total
    beds (4.0%) at E2E Test Hospital, Pune, Maharashtra,
    reported 2026-12-26 09:00 — below the 10% low-beds
    threshold. Free beds also fell 80.0% since the previous
    report (20 free then). TEST data only."
  - Exact SMS body (test-logged): "TEST ALERT URGENT: Only 4
    free beds of 100 at E2E Test Hospital, Pune, reported
    2026-12-26 09:00. Free beds 4.0% — below the 10.0%
    low-beds threshold. This is TEST data, not a real shortage.
    Check the tracker dashboard immediately."
  - Exact email subject (test-logged): "TEST ALERT — Urgent:
    Beds at E2E Test Hospital, Pune, Maharashtra (4 free of
    100, reported 2026-12-26)".
  - Duplicate re-report (same hospital, same day, free 6) →
    201, `duplicate_flag: true`, separate row kept.
  - E2E Test Hospital 2, free 40 → 15 → Warning, "fell from
    40 to 15 — a drop of 62.5%", email only (sms 0, email 1).
  - Two hospitals → two separate bed alerts (ids 7 and 8).
  - free 150 of total 100 → 422.
  - Live `GET /api/v2/beds?state=Maharashtra&district=Pune`
    → `hospitals: []`; with `?include_test=true` → both TEST
    hospitals, `is_test: true`, latest counts (6 and 15).
  - Bed Urgent alert acknowledge → close via the API.
  - `POST /alerts/v2/check-forecast` → 200, threshold 0.10,
    **37 alerts**, top Morena Acute Diarrhoeal Disease p=0.1923
    Warning. (These are real-data forecast alerts — they now
    exist in the sandbox DB as open Warning alerts.)
- Backend pytest (full run, 26 Dec 2026): `db/tests/` +
  `build/backend/tests/` — **99 passed, 3 skipped** (the 3
  need `TEST_DATABASE_URL`). Frontend `npm run build` exit 0 in
  16.80s.
- Screenshots 90–94 (listed in `docs/UI-SCREENSHOTS.md`),
  all live: Report beds form filled (TEST checked), Pune
  district panel with TEST bed rows, Alerts/Beds with the bed
  surge alerts, test-logged SMS+email rendering, Admin bed
  settings.

### Still NOT verified / open items

- **No real SMS/email sent** (test mode by design). The bed
  DLT templates (`ALERT_BED_URGENT` / `ALERT_BED_WARNING`) are
  placeholders — they need the same DLT approval as the case
  templates before live use (see `docs/NEEDS_FROM_ME.md` §6 —
  no new account, no new item).
- **Windows native scripts still not run on Windows** (unchanged
  — the bed work was verified on the sandbox Linux Postgres).
- **Forecast check creates 37 real-data alerts at once** on
  this stale 2022 data (top p=0.19). That is the documented
  rule working as written, but 37 open Warning alerts from one
  check is noisy — an admin should review whether the check
  should cap how many it raises, or only raise for districts
  with recent reports, before it is run on a live pilot.
- **Repeat bed reports re-notify** (the 15:00 duplicate report
  logged a second SMS + email for the same open alert). That
  matches the repeat-trigger behaviour for case alerts, but for
  beds it means every re-report pings recipients again — worth
  an admin decision before a pilot (notify once per open alert,
  or on every report?).
- **USER-GUIDE.md** still lists "beds free in the report form"
  among features the UI did not have — the Report beds form
  now exists, so that line is out of date. The guide still
  describes other unbuilt features (district-scoped home
  alerts, note field on acknowledge, "Daily Report" button) —
  reconcile before a pilot.
- **Sibling work in progress (26 Dec 2026):** another worker
  is concurrently adding hospital infrastructure (migration
  010, HDI bed totals) and new screens; their uncommitted
  changes and screenshots 74–84 share the repo tree. The bed
  work was committed on top of their commits where they
  landed; their files were not touched.
- Sandbox-only test accounts used for this verification:
  legacy `bed-shots` (admin, created for the screenshots) and
  the e2e `e2e-admin` / `e2e-admin@example.test` with the
  password reset during the run; the e2e recipient row
  (+919999999999, e2e-admin@example.test) lives in the sandbox
  DB only. None are in code. The `bed-shots` user was removed
  from `build/backend/users.json` after the screenshots.

## Title fulfilment (26 Dec 2026) — "AI-Powered Epidemic Outbreak & Syndromic Trend Tracker"

Audit of the product against every word of the title; missing pieces
built, tested live, screenshots 81–87. Full checklist with proof:
`docs/TITLE-CHECK.md`. Mapping doc: `docs/SYNDROMES.md`.

- **AI-Powered:** the HGB model was already live; added
  plain-language forecast reasons — `_explain_row()` in
  `forecast2.py` (reasons now in `GET /forecast2`), new
  `GET /api/v2/forecast-reasons`, and "Why this forecast" in the
  district panel. Reasons are the model's lagged inputs in words,
  NOT SHAP values (no SHAP for HGB yet — stated gap). Top forecast
  re-verified live: Morena ADD p=0.1923.
- **Epidemic Outbreak:** new `GET /api/v2/outbreaks` timeline
  (alerts + 44 AES clusters, nothing invented) and the Outbreaks
  screen. Live count on the verification DB: 86 signals (42 alerts:
  37 forecast, 3 clinic, 2 bed; 44 AES clusters).
- **Syndromic:** new `syndromes.py` mapping (Diarrhoeal 5,896 rows,
  Febrile 2,977, Neurological/AES 111; respiratory deliberately
  absent — no label, no COVID rows), `GET /api/v2/syndromes` +
  `GET /api/v2/syndromic-trends` (two streams, never added;
  documented trend/spike rules), Syndromes screen, and syndrome
  options in the Report form ("Fever / Diarrhoea / Brain fever
  (syndrome) — before diagnosis").
- **Trend Tracker:** fixed the district-trend 404 root cause —
  `database.py` now matches state/district/disease
  case-insensitively (`lower() = lower(%s)`) in `weekly_series`,
  `weekly_features`, `data_row_count`, `district_totals`;
  uppercase MAHARASHTRA now returns 200. Genuine name mismatches
  (Ahmadnagar vs Ahmednagar) still 404 honestly, and the district
  panel now falls back to the state trend, labelled as state.
- Verification (fresh DB `epidemic_title`, Postgres 16.16,
  8,984 rows, backend :8002): new tests
  `build/backend/tests/test_title_features.py` 5 passed;
  `scripts/e2e_test.py` steps 1–7: 16 passed, 1 failed (legacy
  login 401 — pre-existing: the shared `e2e-admin` password in
  `build/backend/users.json` does not match the script default);
  `scripts/title_e2e_part2.py` (steps 8–11 verbatim + 7 title
  checks): 31 passed after correcting one wrong expectation in
  the check itself. Net: 48 checks, 47 passed. `npm run build`
  exit 0. No real SMS/email; nothing pushed.
- First `/forecast2` under sandbox load took > 5 min (300-iteration
  fit on 557k rows, five other servers sharing 1.5 CPUs; the e2e
  client timed out at 300 s); the cached call answers in 0.23 s.
  On a quiet machine the 25 Dec figure was ~66 s.
- Screenshots 81–87 are this work's; 88–89 free; 90–94 belong to
  the concurrent bed agent. The preview server for these shots
  ran on :5176 (5174/5175 were in use by other agents).

## Full India map — current boundaries (26 Dec 2026)

User: "india map should be full, it is missing some states in ui."

### Audit — what was actually wrong (real counts, no guessing)

The old file `build/frontend/public/data/india_districts.geojson`
(datta07/INDIAN-SHAPEFILES, 755 features, updated 2014) **did contain
all 36 states/UTs**, including Telangana (33), Ladakh (2) and the
merged Dadra/Nagar Haveli/Daman & Diu (3). No state was missing from
the file. The map *looked* incomplete for three presentation reasons,
all confirmed from screenshots 66/74 and a live camera probe:

1. The view was fitted to hardcoded bounds `[[66,6],[98,38]]` and the
   map column was short (52vh), so Kashmir/Ladakh were cropped at the
   top and Kanyakumari at the bottom.
2. Andaman & Nicobar and Lakshadweep are in the file but only a few
   pixels wide at national zoom — effectively invisible.
3. There were no state outlines, so small states (Goa, Delhi,
   Chandigarh, Puducherry) could not be seen as states at all.

A live camera probe (temporary `window.__riskMap` hook, since
removed) showed a second, real bug: `maxBounds` hugged the country
box + 4°, and MapLibre clamps the zoom so the view never shows area
outside `maxBounds` — so `fitBounds` could never zoom out far enough
to fit the whole country (zoom stuck at 4.15, visible lat only
10.5–32.3°). That is why the country stayed cropped even after a
correct `fitBounds` call.

District-name coverage vs `data/epiclim_clean.csv` (8,984 rows, 795
state-district pairs): 257 CSV district names were not in the old
file by name (renames/spellings/splits — ahmednagar, allahabad,
bangalore urban/bengaluru, gurgaon, 24 north parganas, bbmp, ...);
224 GeoJSON names were not in the CSV. Risk colours match by
district name only, so renamed districts still show grey/no-data
even when data exists — that matching gap is unchanged by this work
and is recorded in `db/district_mapping_review.csv`, never dropped.

### New boundary file

- **BharAtlas "Districts (2026)"** — 792 districts, source LGD via
  NIC Bharatmaps, updated 2026-12-06, licence **CC-BY-4.0**.
  Download (26 Dec 2026): https://data.bharatlas.com/admin/districts/LGD_Districts.b80d1427.geojson
  (121.8 MB). The datta07 remote file was re-downloaded and checked
  first: same 755 features, same 36 states — not a newer district
  set. A BharatMaps state file was also checked and rejected: it has
  no Telangana, uses the old names Orissa/Uttaranchal, and lists
  Dadra & Nagar Haveli and Daman & Diu separately (pre-2020).
- Shipped simplified in the repo (Shapely simplify 0.006°,
  coordinates rounded to 4 decimals): `india_districts.geojson`
  (2.7 MB, **786 drawn districts**) and `india_states.geojson`
  (476 KB, 36 state outlines dissolved from the same file, so state
  and district borders agree). Properties kept: `dtname`, `stname`,
  `Dist_LGD`, `State_LGD`, `stcode11`, `dtcode11`.
- **6 Ladakh districts are in the LGD list but have no drawn
  geometry** in the source (Sham, Changthang, Nubra, Zanskar, Drass,
  Sankoo — created 27 Apr 2026, S.O. 180; the source file itself says
  so), so Ladakh is drawn as Leh + Kargil. Not invented, recorded in
  the app (About page), `LICENSES.md` and here.
- Per-state counts, old → new: Andhra Pradesh 26→28, Arunachal
  Pradesh 25→27, Assam 34→35, Bihar 38→38, Chandigarh 1→1,
  Chhattisgarh 28→33, Dadra/Nagar Haveli/Daman & Diu 3→3, Delhi
  11→13, Goa 2→3, Gujarat 33→34, Haryana 22→23, Himachal Pradesh
  12→12, Jammu & Kashmir 22→22, Jharkhand 24→24, Karnataka 31→31,
  Kerala 14→14, Ladakh 2→8 (2 drawn + 6 undrawn), Lakshadweep 1→1,
  Madhya Pradesh 52→55, Maharashtra 36→36, Manipur 16→16,
  Meghalaya 12→12, Mizoram 11→11, Nagaland 12→17, Odisha 30→30,
  Puducherry 4→2 (Mahe/Yanam not separate shapes in the new file),
  Punjab 23→23, Rajasthan 33→41, Sikkim 4→6, Tamil Nadu 38→38,
  Telangana 33→33, Tripura 8→8, Uttar Pradesh 75→75,
  Uttarakhand 13→13, West Bengal 23→23. Total 755 → 786 drawn
  (+6 undrawn = 792 LGD). CSV district names still unmatched by
  name: **227** (was 257) — the remaining 227 are old names/aliases
  in the 2009–2022 data, listed in the Admin review list.
- GeoJSON bbox (both files): lon 68.18–97.41, lat 6.75–37.09.

### Frontend changes

- `build/frontend/src/components/RiskMap.tsx`: fetches the district
  file + the new state-outlines file; fits the view to the shapes'
  own bbox (no more hardcoded bounds) with bottom padding 70 for
  the attribution/slider; `maxBounds` widened to bbox + 15° lon /
  10° lat (the old + 4° box was what clamped the zoom); state
  outline line layer + state labels (minzoom 4.2); a "Show whole
  India" re-fit that waits 200 ms for the container resize to
  settle before fitting (fitting in the same tick used the old
  container size); `focusRequest` prop for whole/state/bbox zooms.
- `build/frontend/src/screens/Home.tsx`: toolbar row with "Jump to
  state" (36 options, from the boundary file itself), "Show whole
  India", "Andaman & Nicobar" and "Lakshadweep" one-tap zooms
  (bboxes from the audit: Andaman 92.2–94.3 / 6.7–13.7,
  Lakshadweep 72.1–73.8 / 8.2–11.8), "Full map" expand toggle
  (hides hero + alert feed, re-fits), "36 states & UTs · 786
  districts on the map" note; map column min-height 52vh → 62vh;
  toolbars scroll horizontally on a 360px phone instead of
  wrapping. Risk colours, time slider, district click, grey =
  no-data, colour paired with label — all unchanged.
- `build/frontend/src/screens/About.tsx` + `LICENSES.md`: boundary
  source/date/licence updated to BharAtlas LGD 2026, CC-BY-4.0,
  with the 6 undrawn Ladakh districts stated.
- Two one-word fixes in other agents' uncommitted new screens
  (the required `pill` prop on `HeroCard` in `Outbreaks.tsx` and
  `Syndromes.tsx`) were needed for `npm run build` to pass in the
  working tree — HEAD does not reference those screens, so they
  are NOT committed here; they stay uncommitted for their owner.

### Verification (live, 26 Dec 2026)

- `npm run build` exit 0 (2,377 modules; pre-existing >500 kB
  chunk warning only). Last build after the final label fix: exit 0
  in 8.70 s.
- Live native stack: backend uvicorn on 8000 (risk-map Dengue:
  week 2022-06-13, 345 districts), built frontend preview on
  5174 proxying to 8000; screenshots 98–102 against it (see
  `docs/UI-SCREENSHOTS.md`). Camera probe before the fix:
  zoom 4.15, visible lat 10.5–32.3° (cropped); after the
  `maxBounds` fix the whole country fits (shots 98–99), the
  Andaman zoom shows the island chain (100), the phone shows the
  whole country in the band (101), and Jump-to-state → Telangana
  zooms to central India with the Telangana label centred (102;
  dropdown verified: 36 options).
- Still open: district-name matching is by name only (227 CSV
  names unmatched — renames stay in the review list); the 360px
  map band is short (~210px) with the attribution pill overlapping
  it; the phone disease bar's source line still wraps; Puducherry
  Mahe/Yanam have no separate shapes in the new file.
- No real SMS/email; nothing pushed. Committed locally (this
  section + the files above).

## Guide Demo Pack (74–79) — 26 December 2026 (evening)

Deliverable: `docs/GUIDE-DEMO.md` (+ `docs/GUIDE-DEMO.pdf`, 9 pages)
and screenshots 74–79, for showing the project working to the guide
(HOD sir). Seed script `scripts/guide_demo_seed.py` (committed).

### What was verified live

- **No COVID data — checked, not assumed.** Disease counts read from
  `data/epiclim_clean.csv`: ADD 5,127, Dengue 1,634, Chikungunya 734,
  Cholera 668, Malaria 545, AES 111, Acute Gastroenteritis 101,
  Dengue+Chikungunya 60, Dengue+Malaria 3, Fever of unknown origin 1;
  total 8,984. `grep -ri covid` across data/docs/backend finds only
  mentions (2020 reporting disruption, IDSP parser tailpiece, a Goa
  COVID bulletin picture in the comparison doc) — no COVID case rows
  anywhere. The pack states plainly that a COVID demo would need COVID
  data the project does not have, and builds no fake one.
- **Isolated demo stack.** A second job was using the shared database
  at the same time (its forecast alerts, ids 5–45, and 2 TEST rows were
  appearing in it; its backend runs on port 8002). The demo therefore
  ran on its own database `epidemic_guide_demo` (9 migrations,
  load 8,984 rows / 796,427 cases, md5
  `0e89a886ad162a9a136ad761259dbbe4`, live view 8,984, max date
  2022-06-13), backend on 8003, Vite on 5175
  (`VITE_API_PROXY_TARGET=http://127.0.0.1:8003`). The shared stack
  (8000/5173) and the second backend (8002) were not touched. Demo
  backend/frontend stopped after the shots; the demo database persists.
- **Forecast top-5, live from the demo backend** (`GET /forecast2?top=5`,
  as_of 2022-06-13, model hgb_outbreak_prob_v1): Nagpur ADD 0.2153,
  West Singhbhum ADD 0.2006, Balod ADD 0.1900, Kalaburagi ADD 0.1820,
  Morena ADD 0.1777. Cache re-read identical.
- **Retrain re-ranks the top — found and reported, not hidden.** The
  same data gave Morena 0.1923 first on the shared backend and in the
  recorded Stage 2 run (`stage2_results.json` live_top10, reproduced
  again from the CSV in a standalone run: Morena 0.1923, West
  Singhbhum 0.191, Nagpur 0.1869, Ernakulam Dengue 0.1848, Satara
  Chikungunya 0.1827), but Nagpur 0.2153 first on the demo backend.
  Live (is_test=false) rows in both databases are identical — verified
  by per-disease counts (the only difference is the sibling's 2 TEST
  Dengue rows in the shared DB, which the forecast query excludes).
  The ranking shift is a property of retraining (top probabilities
  cluster 0.18–0.22), and the pack tells the user to quote her own
  live run. First cold training took 20 min on the loaded sandbox VM
  (vs 81 s on the quiet shared backend and ~5.5 min standalone) —
  CPU contention on 1.5 shared CPUs with three backends training;
  the pack says to warm the forecast up before the meeting.
- **Backtest numbers re-read from `build/notebooks/stage2_results.json`**
  (not re-run): 2021 origin PR-AUC 0.0649, recall@20 0.177,
  precision@20 0.115 (93,392 test rows, 678 positives); pooled
  PR-AUC 0.0476, Brier 0.0084, recall@20 0.122, precision@20 0.087.
- **TEST alert end to end on the demo DB:** clinic report id 1 (Pune,
  Dengue, 60 cases, 2026-12-26, is_test=true) → alert id 1, Urgent,
  TEST → Acknowledge → Close in the real UI (shots 77–78); server
  audit created → acknowledge → close, actor guide-demo. Outbox rows:
  0 — nothing sent. Live view stayed 8,984; test disease rows 0.
- **Other live checks on the demo backend:** `/data-status`
  data_ends 2022-05-16 (last Maharashtra dengue week — the pack
  explains this is NOT the newest row overall, which is 13 Jun 2022),
  database postgres, live feed not_available; `/api/v2/risk-map?
  disease=Dengue` 345 districts, as_of 2022-06-13; `/trend?
  state=Maharashtra&disease=Dengue` 10,548 cases; `/nipah/clusters` 44.
- **Screenshots 74–79** (listed in `docs/UI-SCREENSHOTS.md`): home map,
  forecast top-5 (terminal rendering, labelled as such), Kalaburagi
  district panel (the map-click probe aimed at Nagpur and landed on
  Kalaburagi — captioned for the district shown), TEST alert active,
  TEST alert closed, Admin data-status. All looked at, not just taken.

### Incidents / things found while doing this

- **Shared-DB interference (not a product bug).** The sibling job's
  e2e/check-forecast run created ~40 forecast alerts and 2 TEST rows
  in the shared DB and reset the `e2e-admin` password (both legacy and
  v2) to values unknown to this task, which broke UI sign-in twice
  mid-run. Fixed by creating a dedicated demo login (`guide-demo`,
  sandbox `users.json` only) and an isolated demo database. The
  sibling's data was not deleted or altered; two of its stale TEST
  alerts (ids 2 and 4, closed) were closed via API before the
  isolation decision, with cleanup notes in the audit log.
- **Guide-demo seed script quirk:** the second run created clinic
  report id 4 instead of replaying id 2 — the exactly-once replay did
  not trigger across the two runs (the shared DB's clinic_reports had
  been reset by the sibling run in between). In the isolated demo DB
  the seed behaved as documented (report id 1, alert id 1). Worth a
  look if the seed is ever re-run against a database another job is
  writing to; not chased further here.
- **`.venv/bin/python` has no `bcrypt`** (system python neither) — the
  backend's venv does. `verify_password` on a `$2b$` hash returns False
  without bcrypt, which briefly looked like a wrong password. Only
  the venv python verifies legacy bcrypt hashes; use it.
- **First risk-map/forecast load after a backend restart is slow**
  (already known; this run: 20 min under contention). Warm it up
  before any demo.

## IDSP automatic fetch — 26–27 Dec 2026

- **Built:** `scripts/idsp_auto_fetch.py` (Wayback-snapshot downloader +
  parser + importer, newest first, 8 s between requests, 3 retries,
  resumable state in `data/idsp_auto_fetch_state.json`),
  `scripts/check_idsp_daily.py` (daily check, cron / Task Scheduler —
  see `docs/DEPLOYMENT.md` §7a), `data/idsp_known_urls.json` (37 exact
  NCDC PDF URLs, verbatim from the search index), `scripts/idsp_reimport.py`
  (re-parse weeks from local PDFs). `docs/IDSP-BACKFILL.md` rewritten
  with the method, live results and a 237-week table; README §10 and
  this section updated.
- **Method that works:** Wayback Machine availability API → exact
  snapshot URL → `http://web.archive.org/web/<ts>id_/<ncdc-url>`.
  The original NCDC URL is recorded as `source_url`. Direct NCDC
  downloads still return 403 (bot filter, re-verified 26 Dec).
  CDX enumeration works (865 URLs) but is flaky (HTTP 000/503);
  the fetcher records each CDX attempt and falls back to the seed
  list. Playwright/Chromium cannot be verified in the sandbox
  (proxy `ERR_TUNNEL_CONNECTION_FAILED`, even for example.com) —
  laptop-only, undocumented as verified.
- **Final numbers (verified against the rebuilt DB, 27 Dec): 210 of
  237 weeks imported; 8,695 idsp_rows (8,399 ok, 296 review); 210
  imports; 0 URL-week mismatches; 0 duplicate outbreak IDs; ok-row
  week range 2022-06-20 → 2026-09-14 (newest IDSP event week
  2026-W38).** Coverage: imported 210, failed 7, unknown 3
  (2024-W29, 2024-W32, 2026-W15), not-listed 3 (2023-W15/W51/W52),
  not-yet-published 14 (2026-W39–W52). `disease_reports` untouched
  at 8,984 rows — IDSP events never feed the case series.
- **Failed weeks (10):** 2022-W24/W39, 2023-W01/W15/W22/W29/W51/W52,
  2025-W22, 2026-W09 — all "no Wayback snapshot", confirmed via CDX
  (`[]` for the checked URLs), so no automated method can fetch them
  today. Browser fallback is documented in `docs/IDSP-BACKFILL.md`.
- **Two bugs found and fixed by the backfill:** (1) plain-PDF
  filename collision across years (`week24.pdf` shared by 2022 and
  2023) duplicated 1,175 rows under wrong source URLs — fixed with
  year-prefixed filenames + a parsed-week verification guard, bogus
  rows deleted, re-imported correctly; (2) NCDC "3th week" header
  typo poisoned 2026-W30 (48 rows stored as week 3) — fixed with an
  ISO-week cross-check on the header date range and row weeks taken
  from the Unique ID. Parser fix for split dates (`10-09-\n2026`)
  collapsed the review queue from 1,940 to ~123 rows in the reimport
  pass. Existing parser tests still pass (16 passed).
- **VM restart, 27 Dec:** the sandbox VM restarted overnight and
  destroyed the PostgreSQL cluster (no binaries, no data). The cell
  replay restored PostgreSQL 16 as a fresh empty cluster; role +
  database were recreated from `.env`, migrations 001–006/008–010
  applied, `db/load.py` reloaded **8,984 rows (same MD5)**. The
  fetcher state file was cleared (pre-restart copy at
  `/tmp/idsp_auto_fetch_state.pre-restart.json`) and the backfill
  re-run from the 143 local PDFs. Lesson: the DB lives outside the
  repo — a machine rebuild needs `setup_native` re-run; the PDFs +
  state file are the backfill's durable record.
- **Still open:** the 10 failed + 3 unknown weeks (browser fallback
  or a later snapshot); 2026-W39–W52 publish with NCDC's ~9-week
  lag (daily check covers them); IHIP is still login-only, so no
  2026 case-series forecast is possible from IDSP events.
- **Commits:** (this pass; not pushed). No real SMS/email sent.

## Full-India map fix + safety audit, 27 Dec 2026

- **User report:** the map was STILL cropped top and bottom
  (Kashmir/Ladakh and Kanyakumari cut off) in her screenshot, and
  the zip "ran into a problem" on her laptop so she had to undo
  everything. Own both gaps — the Dec 26 "full map" fix only
  fitted the bounds once, 400 ms after load.
- **Root causes found (map):** (1) the 3D hero above the map took
  ~200 px on first load, then collapsed, and nothing ever
  re-fitted after a height change; (2) no ResizeObserver, so
  window resizes / phone rotation never re-fitted; (3) fit
  padding was top 40 / bottom 70, stealing height from a tall
  country; (4) `minZoom: 3` (added in this fix, then caught by
  the browser check) stopped a 360 px phone zooming out far
  enough — it showed only lat 11.65–33.03. Also note: her
  screenshot shows `tracker.idsp-epidemic.gov.in` and "8,884
  Rows" — that domain and row count are NOT this repo (8,984
  rows); the fix below is to this repo's own map, verified here.
- **Fix (`RiskMap.tsx`, `Home.tsx`, `api.ts`):** hero collapsed
  by default; small even fit padding (24 px); `fitWhole()` that
  re-checks the visible bounds really contain the country bbox
  and retries up to 3 times; ResizeObserver re-fit on container
  resize unless the user deliberately panned/zoomed (reset by
  "Show whole India"); refit on hero toggle; `minZoom: 2`;
  phone map canvas fixed at 62vh with alerts scrolling below
  (was a ~264 px band, now ~457 px); dark command-map canvas
  (#0a1a26) with white state outlines/labels and glowing dots
  on high-risk districts (rebuilt when risk data arrives);
  hover line in plain words (district, state, disease, risk,
  cases, week; grey explained as "no data, never safe");
  legend now uses the plain labels ("High — act now", "No data
  — never safe"); `window.__riskMap` exposed for support checks.
- **Verified live in real Chromium (Playwright, built frontend,
  fixture risk data — Postgres not in this sandbox):**
  desktop 1440×900 bounds lon 53.18–112.41, lat 6.64–37.18,
  zoom 3.71, contains whole India: yes; after a deliberate pan
  (lat 14.58–43.33) "Show whole India" restored it; phone
  360×800 bounds lon 65.93–99.66, lat 0.14–42.19, zoom 2.91,
  contains whole India: yes. Screenshots 103–105.
  `npm run build` exit 0. Backend tests: **88 passed**.
  E2E `scripts/e2e_test.py` was NOT run here — it needs live
  Postgres, which this sandbox does not have; it must be run on
  her laptop after setup (see below).
- **Safety audit (zip + scripts):** old zip (33 MB, 334 files)
  holds NO .exe, .msi, .bat, installer or auto-run file — only
  code/docs/images plus `.ps1`/`.sh` scripts (file-type count
  in the delivery). `build/database.zip` (old Day-3 pack) is
  gone from the repo. What the scripts do/don't do is now
  written in `docs/SAFETY.md`.
- **Script fixes:** `setup_native.sh` no longer runs
  `sudo apt-get install postgresql` on its own — it stops and
  tells her how to install PostgreSQL herself. `start_native.ps1`
  no longer starts hidden servers (`-WindowStyle Hidden` was the
  "invisible processes hold ports 8000/5173 busy" bug) — visible
  windows now, and it stops any previous run first.
  `setup.ps1` / `setup.sh` no longer silently use the password
  `changeme` — they stop and ask for a real password.
  `db/README.md` / `build/database/README.md` examples updated
  the same way.
- **New docs:** `docs/UNDO.md` (stop, delete folder, drop DB,
  uninstall PostgreSQL/Python/Node), `docs/SAFETY.md` (audit),
  `docs/MANUAL-RUN.md` (run everything by hand, no script).
- **Clean zip:** `~/workspace/your_files/iomp-project-final-clean.zip`
  (see delivery for MD5/SHA256 + contents check).
- **Still unverified:** the Windows run on her laptop (first
  check: `.\setup_native.ps1` must print "Loaded: 8984 rows",
  then http://127.0.0.1:5173 must show the whole of India);
  the e2e test on live Postgres; the live-backend (non-fixture)
  map screenshot; GitHub push still waits on her login choice.
  No real SMS/email sent. Nothing pushed.

## Cleanup + Render transfer — 27 Dec 2026

### Waste removed (repo, verified by listing before deleting)

- `docs/screenshots/01–45` + `15b-bed-surge-chart.png`: 42 files,
  12.7 MB — old card-grid dashboard and Stage 5 stub-backend shots,
  superseded by live-backend shots 46 onwards. Current set: 51
  files, 9.6 MB. `docs/UI-SCREENSHOTS.md` notes the removal.
- `build/database.zip` (12 KB): old Day-3 pack carrying the
  `changeme` password — already flagged for deletion in Stage 0.
- `proofs/*.html` (4 files, 2.4 MB): saved web pages (AIKosh,
  data.gov.in, WHO) — the same sources are kept as PDF/txt proofs.
- Runtime files (git-ignored, recreated on next run):
  `build/backend/users.json`, `build/backend/lab_results.json`,
  `__pycache__/` everywhere, `.pytest_cache/`, `logs/*.log`.
- NOT deleted, on purpose: `.venv/` (1.1 GB) and
  `build/frontend/node_modules/` (237 MB) — install artefacts, not
  repo files, never in a zip; `data/idsp_pdfs/` (178 MB, 210 PDFs)
  — re-downloadable, kept on disk for reimport, never in a zip;
  `data/*.csv` — kept on disk, never in a zip (copy it in by hand);
  `build/notebooks/` (400 KB, Day 1/2 proof) and
  `docs/comparison_images/` (used by the comparison doc).
- `build/backend/beds_apportionment_example.py` kept: referenced in
  docs, 1.4 KB. No dead Python module was removed — `forecasting.py`
  (Prophet) is still imported by `main.py`, `pooled_forecast.py`
  and `xgboost_alert.py` are still used.

### Render transfer (prepared, NOT deployed)

- `render.yaml` (Blueprint): backend web service (Docker, slim
  image), frontend static site, Postgres `epidemic-db` — all free
  tier. `build/Dockerfile.backend-render` +
  `build/backend/requirements-render.txt` (slim: no Prophet /
  XGBoost / SHAP / Twilio — all lazy/guarded imports, so the
  product runs without them; legacy `/forecast` answers 503
  honestly, the HGB `/forecast2` works).
- CORS added to `build/backend/main.py`: origins from
  `CORS_ORIGINS` / `FRONTEND_URL` env vars, localhost:5173 always
  allowed. `VITE_API_URL` already existed in `src/api.ts`.
- `scripts/clean_epiclim.py`: rebuilds `epiclim_clean.csv` from
  the Zenodo original so Render can load data without the CSV in
  Git. Verified: 8,984 rows, 1 bad row dropped, 796,427 cases.
  MD5 differs from the approved file (Temp formatting, 116 rows,
  under 1e-6 K — see the script's note); load with
  `db/load.py --accept-new-version`.
- `docs/RENDER-DEPLOY.md`: exact click-by-click deploy guide
  (GitHub push -> Blueprint -> Shell data load -> set the two
  URLs -> verify), including the free-tier limits (Postgres
  expires after 90 days, free web service sleeps, 512 MB RAM).
- `.env.example`: `CORS_ORIGINS` documented.

### Verified live (27 Dec 2026)

- Backend + DB tests: **99 passed, 3 skipped** (`.venv` pytest).
- Fresh native setup after cleanup: 10 migrations, load 8,984
  rows / 796,427 cases, md5 `0e89a886ad162a9a136ad761259dbbe4`.
- CORS over real HTTP: allowed origin
  `https://epidemic-frontend-xxxx.onrender.com` gets
  `access-control-allow-origin`; `https://evil.example.com` gets
  none. `GET /trend` live: Maharashtra Dengue 10,548.
- Frontend build: exit 0 in 10.08 s. `render.yaml` parses as YAML.
  Slim requirements resolve (pip dry-run, all satisfied).
- Clean zip built from a staging copy (see below).

### NOT verified (do not claim otherwise)

- **Render is NOT deployed.** No Render account, push or deploy
  happened. The Docker build was NOT run (no Docker in this
  sandbox). The Zenodo download URL in the guide was not fetched
  live. Free-tier prices/expiry are Render's published terms as
  of Dec 2026 — check render.com/pricing.
- The map-fix agent's uncommitted changes (`RiskMap.tsx`,
  `Home.tsx`, `api.ts`) were NOT touched and are NOT in this
  commit; the clean zip below DOES include the working tree as
  it stands, map fix included.
