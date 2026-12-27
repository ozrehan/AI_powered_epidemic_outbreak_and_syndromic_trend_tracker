# Backend — Day 4 (built)

FastAPI backend for the epidemic tracker. Plain words: this is the
part that answers questions from the dashboard (Day 5). It reads the
real data, runs the real Prophet model, and never invents numbers.

> **Update, 25 December 2026 — Postgres only.** The CSV-fallback
> mode described below was removed: Postgres is now the only source
> of truth (`database.py` requires `DATABASE_URL` and the server
> refuses to start without a reachable Postgres). The test record
> further down ("What was tested", 24 December 2026) was run in
> the old CSV-fallback mode — its numbers (forecasts, beds,
> totals) must be re-verified against Postgres before being
> quoted again. Do not run the server expecting it to read a CSV.

## Files

- `main.py` — the FastAPI app and the APIs.
- `database.py` — reads the data from Postgres only (see below).
- `forecasting.py` — fits Prophet once per state/disease and keeps
  it in memory, so an API call is fast.
- `models.py` — the shape of each API's answer.
- `requirements.txt` — what to install.
- Alerts live in the Postgres `alerts` table — there is no
  `alerts.json` any more.

## The APIs (4, plus /models)

| API | What it does |
| --- | --- |
| `GET /` | Health check: project name, status, which database mode is running |
| `GET /forecast?state=Maharashtra&disease=Dengue` | Prophet forecast, next 4 weeks |
| `GET /trend?state=Maharashtra&disease=Dengue&weeks=52` | Weekly cases, most recent weeks, oldest first |
| `GET /beds?state=Maharashtra` | Total beds vs beds needed from the forecast |
| `GET /alerts` | Surge alerts, newest first (starts empty) |
| `POST /alerts/check?state=Maharashtra&disease=Dengue` | Check the forecast against the alert rule; writes an alert row only if the rule is crossed |
| `GET /models` | The 4 real model test scores (Prophet vs XGBoost) |

Open `http://127.0.0.1:8000/docs` in the browser to try them all.

## How the forecast works (honest version)

- Prophet is fitted **once** per state/disease and cached. Fitting
  on every call would take minutes each time.
- Training weeks are all weeks up to the end of 2021 — exactly like
  Day 1. The forecast is for the weeks after that, so for
  Maharashtra dengue the 4 forecast weeks are 2022-01-03,
  2022-01-10, 2022-01-17 and 2022-01-24.
- Same Prophet settings as Day 1: yearly seasonality on, weekly
  and daily seasonality off.
- Prophet sometimes predicts **negative** cases in quiet weeks
  (Day 1 saw down to -10.6). A negative forecast means "about zero
  cases". The raw number is returned so it stays checkable
  against Day 1.
- The main forecast number (`predicted_cases`) matches Day 1
  exactly. The lower/upper ends of the range wobble a little
  between runs — Prophet draws random samples for the range.
- If Prophet is not installed, `/forecast` answers **503** and
  shows the stored test scores instead. No numbers are invented.
- For any other state/disease, the same method is used on that
  combo's own weekly series, and the reply says no backtest
  scores exist for it yet (only Maharashtra dengue was
  backtested, Day 1 and Day 2).

## The alert rule (stated openly)

Alert when the biggest forecast week is **more than 2x the average
of the last 4 real weeks**. Example: Maharashtra dengue, last 4
real weeks averaged 10.5 cases/week, so the threshold was 21.0.
The January forecast peaked at 0.2, so no alert was raised.
An alert row is written only when the rule is crossed.

## Beds — what is real and what is assumed

- Bed totals are real, from **"Health Dynamics of India 2022-23"
  (MoHFW), as on 31.03.2023**: India 8,18,661; Maharashtra 62,289;
  Telangana 21,612. Only these three are in the code — add a state
  only with a real published source.
- Beds needed = forecast cases in the next 4 weeks x **10%**.
  The 10% is an **assumption** (about 1 in 10 dengue cases needs a
  hospital bed), not a measured rate. No file we have measures it.
- The HMIS 2010-11 file has **no bed counts and no districts**, so
  it cannot give bed numbers. There is **no live "beds free now"**
  source — this is beds needed vs TOTAL beds.
- In January the dengue forecast is near zero (low season), so
  beds needed for Maharashtra dengue is 0.0. That is the real
  answer for January, not a bug.

## One database: Postgres

Postgres is the only source of truth. Set `DATABASE_URL` and the
server reads the Day 3 TimescaleDB tables (`cases_weekly`,
`model_runs`, `alerts`). Without it — or if Postgres cannot be
reached — the server refuses to start, with a plain error message.
There is no CSV fallback: CSV files are loader input only, and
the loader lives elsewhere. The health check (`GET /`) reports
`database_mode: "postgres"` when the database is up.

No password is ever written in the code. `DATABASE_URL` comes
from the environment only.

## Run it (Windows laptop, VS Code)

In the VS Code terminal, in this folder
(`iomp-project\build\backend`):

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

First run takes a few extra minutes: Prophet downloads and builds
CmdStan (its maths engine) once. After that it is fast.

The Postgres database is REQUIRED, not optional — the server
refuses to start without it. Start Day 3's Docker database first
(see `build/docker-compose.yml`), then set `DATABASE_URL` in the
same terminal before starting uvicorn, with your own password:

```bat
set DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/epidemic_tracker
```

Then open `http://127.0.0.1:8000/docs`.

## Test it — exact URLs and what you should see

(Maharashtra dengue. All tested on 24 December 2026 in CSV
fallback mode — see "What was tested" below.)

Health check — `http://127.0.0.1:8000/`

```json
{"project": "AI-Powered Epidemic Outbreak & Syndromic Trend Tracker",
 "status": "ok", "database_mode": "postgres",
 "prophet_installed": true, ...}
```

Forecast — `http://127.0.0.1:8000/forecast?state=Maharashtra&disease=Dengue`

```json
{"state": "Maharashtra", "disease": "Dengue", "model": "prophet",
 "trained_on": "2009-09-14 to 2021-12-27 (642 weeks)",
 "forecast_weeks": [
  {"date": "2022-01-03", "predicted_cases": -10.6, "actual_cases": 0.0},
  {"date": "2022-01-10", "predicted_cases": -8.0,  "actual_cases": 0.0},
  {"date": "2022-01-17", "predicted_cases": -2.1,  "actual_cases": 0.0},
  {"date": "2022-01-24", "predicted_cases": 0.2,   "actual_cases": 0.0}],
 "backtest": {"prophet_2022": {"mae": 5.9, "rmse": 8.6}, ...}}
```

These 4 numbers match the Day 1 notebook exactly (-10.6, -8.0,
-2.1, 0.2). Negative means about zero cases in January.

Trend — `http://127.0.0.1:8000/trend?state=Maharashtra&disease=Dengue&weeks=52`

`weeks_available: 662`, `total_cases: 10548`. Last 3 weeks:
2022-05-02: 0 cases, 2022-05-09: 9 cases, 2022-05-16: 33 cases.
First week in the file: 2009-09-14: 96 cases.

Beds — `http://127.0.0.1:8000/beds?state=Maharashtra`

```json
{"state": "Maharashtra", "disease": "Dengue", "total_beds": 62289,
 "forecast_cases_next_4_weeks": 0.2,
 "hospitalisation_rate_assumption": 0.1,
 "beds_needed": 0.0, "beds_free_after_need": 62288, ...}
```

Telangana gives `total_beds: 21612`.

Alerts — `http://127.0.0.1:8000/alerts` returns `[]` (empty —
no alert has been raised). To check the rule, send a POST
(in the docs page, click "Try it out" on POST /alerts/check):

`POST http://127.0.0.1:8000/alerts/check?state=Maharashtra&disease=Dengue`

```json
{"rule": "Alert when the biggest forecast week > 2.0x the average of
 the last 4 real weeks (10.5 cases/week, so threshold = 21.0).",
 "recent_4_week_average": 10.5, "threshold": 21.0,
 "alert_raised": false, "alert": null}
```

Models — `http://127.0.0.1:8000/models` returns the 4 real rows:
Prophet 2021 MAE 14.1 / RMSE 20.4; Prophet 2022 MAE 5.9 /
RMSE 8.6; XGBoost 2021 MAE 14.6 / RMSE 21.4; XGBoost 2022
MAE 17.4 / RMSE 22.5.

## What was tested (24 December 2026, this sandbox)

- Server started with uvicorn; `/docs` returned 200.
- All 7 endpoints hit with curl in **CSV fallback mode**:
  `/`, `/forecast`, `/trend` (52 and 662 weeks), `/beds`
  (Maharashtra and Telangana), `/models`, `GET /alerts`,
  `POST /alerts/check`. All returned 200 except a bad state
  name, which correctly returned 404.
- `/forecast` for Maharashtra dengue reproduces Day 1 exactly.
  `/forecast` also works for other combos (Maharashtra Malaria
  fitted and returned numbers; no backtest scores claimed).
- Alert **write** path tested: a test alert row was written to
  `alerts.json` and read back through `GET /alerts`, then
  deleted, so alerts start empty again. But no real alert has
  ever been raised through `POST /alerts/check` — the January
  forecasts are too low to cross the rule (Maharashtra dengue
  0.2 vs threshold 21.0; Telangana dengue -0.9 vs 3.0).
- **Postgres mode was NOT tested live.** There is no Postgres
  or Docker in this sandbox, so `DATABASE_URL` was never set.
  The Postgres SQL in `database.py` is written but untested —
  test it on the laptop after Day 3's Docker database is up.
- Known rough edges: checking `/alerts/check` twice with the
  same forecast writes two alert rows; the forecast always
  covers the first 4 weeks after 2021 (January 2022), so the
  alert rule is really checking a January forecast, not "next
  week from today". Both are fine; fix on Day 5
  if they matter.

---

## Hardening update (24 December 2026)

### POST /ingest — upload a new weekly CSV

Same format as `data/epiclim_clean.csv`. Required columns:
`date, state_ut, district, disease, cases, deaths, preci, LAI,
Temp`. Extra columns in the real file (`year, week, Latitude,
Longitude`) are accepted, not required. Every row is validated:
date must parse, be a Monday, and not be in the future; cases
must be a whole number >= 0; deaths / rain / LAI / temperature
must be numbers >= 0 when present (empty deaths is allowed, as
in the real file). Bad rows are rejected with a reason and the
good rows still load. A bad file (missing column, unreadable,
or zero valid rows) returns **400** with a clear error.

```bash
curl -F "file=@test_ingest_high_week.csv" http://127.0.0.1:8000/ingest
```

```json
{"rows_added": 8, "rows_rejected": [],
 "new_latest_date": "2022-06-13", "states": ["Maharashtra"],
 "districts": ["Ahmednagar", "Aurangabad", "Kolhapur", "Nagpur",
  "Nashik", "Pune", "Satara", "Thane"],
 "database_mode": "postgres",
 "stored_in": "cases_weekly table (Postgres)", ...}
```

- Rows are inserted into the Postgres `cases_weekly` table. The
  real file `epiclim_clean.csv` is NEVER overwritten (verified:
  its md5 was `0e89a886ad162a9a136ad761259dbbe4` before and after
  ingest). CSV is loader input only — the loader lives elsewhere.
- Duplicates are NOT removed (the source file has duplicates).
- The forecast cache is cleared on ingest, so later calls refit.
  Note: the Prophet forecast still covers January 2022 (it trains
  on data up to end-2021), so ingesting a May 2022 week does NOT
  change `/forecast` or `/beds` — it changes `/trend` and the
  observed-surge alert check, which look at the latest real week.
- To reset to real data only: delete the ingested rows from the
  Postgres `cases_weekly` table (the loader owns this — there is
  no ingested CSV file to delete any more) and restart.

### XGBoost alert check + SHAP reasons

`GET /alerts/xgboost-check?state=Maharashtra&disease=Dengue`
and the `xgboost_check` section of `POST /alerts/check`:

- **Observed-surge rule** (raises the alert): the latest real
  week has more than 2x the average cases of the 4 weeks before
  it. The TEST week (120 cases, 2022-05-23) crosses it: 120 vs
  threshold 21.0. Note the real week before it (33 cases,
  2022-05-16) already crossed it too (33 vs 4.5) — the surge was
  already in the real data; the TEST week makes it big.
- **XGBoost + SHAP** (the explanation): the verified Day 2 model
  predicts that latest week from past weeks only, and SHAP says
  which past-week facts pushed the prediction up or down. Every
  alert carries a plain-language `reason` string, e.g. "Cases
  jumped to 120 in the week of 2022-05-23, vs an average of 10.5
  in the 4 weeks before (threshold 21.0). XGBoost predicted 12.1
  cases for that week (actual 120). Strongest driver:
  temperature last week was 312.1 K (about 39 C), which pulled
  the prediction down by 8.95 cases."
- SHAP (`shap.TreeExplainer`, shap 0.54.1) installed and ran live
  in the sandbox. If SHAP is unavailable at runtime, the code
  falls back to XGBoost feature-importance and says so in the
  response. Full numbers, including the model's misses (it
  predicted 12.1 for the 120-case TEST week and 103.2 for the
  real 33-case week), are in `SHAP-NOTES.md`.

### District beds — estimate only, never measured

`GET /beds?state=Maharashtra&district=Pune` (no share) returns
the state total only and says district beds are not measured.
With a share — `&district_facility_share=0.12` — it returns
`district_beds_estimate: 7475` with the basis stated:
"Estimate, apportioned from state total: Pune beds = 62289 x
0.12 (the supplied share of the state's facilities). NOT
measured". Formula: district beds = state beds x district share
of facilities (`beds.py: apportion_district_beds`). We have no
district facility-count file, so the caller must supply the
share and its source. `beds_apportionment_example.py` shows the
same split with EXAMPLE shares (Pune 0.12 → 7,475).

### TEST file warning

`test_ingest_high_week.csv` is **synthetic TEST data, not real
cases** (one week, 2022-05-23, Maharashtra dengue, 120 cases
across 8 districts). See `TEST-INGEST-README.md`. Never cite the
120 cases or anything derived from it as a real figure. After
the verification run below, `data/epiclim_ingested.csv` contains
exactly those 8 TEST rows and `alerts.json` contains exactly one
alert (the TEST-week surge alert, id 1).

### What was verified (24 December 2026, this sandbox)

- Server in CSV-fallback mode; `/forecast` before and after
  ingest reproduces Day 1 exactly (-10.6, -8.0, -2.1, 0.2);
  `/beds` Maharashtra 62,289 total, 0.0 beds needed, before and
  after; `/trend` after ingest shows 2022-05-23: 120 cases,
  total 10,668 (was 10,548).
- `POST /ingest` with the TEST file: 8 added, 0 rejected, 200.
  Bad files return 400: missing `Temp` column; non-Monday date
  (2022-05-24, Tuesday); future date (2027-01-04); negative
  cases (-5). A mixed file (1 good + 1 non-Monday) returns 200
  with 1 added and 1 rejected with its reason.
- `POST /alerts/check` after ingest: `alert_raised: true`, alert
  id 1 saved (120 cases, threshold 21.0, with the reason string);
  the Prophet rule itself did NOT cross (0.2 vs 81.0) — the alert
  came from the observed-surge rule. `GET /alerts` reads it back.
- `/beds` with share 0.12 returns 7,475 for Pune; without a share
  the estimate is null with the not-measured message; share 1.5
  returns 422; unknown state returns 404.
- SHAP ran live on the real Day 2 model for both sample weeks;
  the fallback to feature-importance was tested by simulating a
  missing `shap` module.
- **Bug found and fixed during verification:** the first ingest
  implementation appended raw uploads to the ingested file, so a
  9-column upload followed by a 13-column upload corrupted the
  file (`ParserError: Expected 9 fields in line 3, saw 13`,
  HTTP 500 on the mixed-file test). Fixed by rewriting the file
  whole in canonical 13-column shape; re-tested both orders
  (13-then-9 and 9-then-13) — both re-read cleanly.
- **Postgres mode was NOT tested live.** There is no Postgres or
  Docker in this sandbox, so `DATABASE_URL` was never set. The
  Postgres `INSERT` in `database.py: ingest_rows` and the
  `weekly_features` SQL are written but untested — test them on
  the laptop after Day 3's Docker database is up. The Postgres
  `save_alert` also has no `reason` column in the Day 3 schema,
  so the reason is carried in the message there; add a `reason`
  column to the alerts table if the reason needs querying.
- Known limits: ingest does not change the January 2022 Prophet
  forecast (trains ≤ 2021); the observed-surge rule already fired
  on the real 2022-05-16 week before any TEST data; XGBoost
  under-predicts surges and over-predicts on extreme-temperature
  weeks (see SHAP-NOTES.md); checking `/alerts/check` twice
  writes two alert rows.
