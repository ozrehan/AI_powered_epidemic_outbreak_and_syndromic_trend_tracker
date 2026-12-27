# Guide Demo Pack — show the tracker working to HOD sir

**Verified live: 26 December 2026.** Everything below was run against a
fresh native stack (local PostgreSQL 16, backend + frontend, no Docker)
loaded from `data/epiclim_clean.csv` (md5 `0e89a886ad162a9a136ad761259dbbe4`):
**8,984 rows / 796,427 cases, 795 districts, newest report 13 Jun 2022.**

In the sandbox the demo ran on its own database (`epidemic_guide_demo`)
and ports (backend 8003, frontend 5175) so a second job using the shared
database could not disturb it. **On your laptop the same steps use the
normal ports: backend `http://127.0.0.1:8000`, frontend
`http://127.0.0.1:5173`.** Nothing below is different on your laptop
except the port numbers.

## 0. Before the guide arrives (do this first, not in front of him)

Takes about 10 minutes, most of it waiting for the first forecast.

```bash
# 1. Start the stack (from the repo root). First time only: ./setup_native.sh
./start_native.sh
#    Expect: "Backend: http://127.0.0.1:8000" and "Dashboard: http://127.0.0.1:5173"

# 2. Warm up the forecast NOW — the first call trains the model and is
#    slow (minutes on a laptop; 20 min on the loaded sandbox VM, 81 s on
#    a quiet one). The page shows "Loading risk data…" until it is done.
curl -s "http://127.0.0.1:8000/forecast2?top=5"
#    Expect: HTTP 200, "as_of_date": "2022-06-13", 5 districts. If it
#    takes a long time, wait — do not restart the backend mid-training.

# 3. Seed the demo TEST alert (needs .env loaded for DATABASE_URL):
set -a; . ./.env; set +a
E2E_ADMIN_PASSWORD=<your-e2e-password> \
GUIDE_DEMO_PASSWORD=<choose-a-demo-sign-in-password, 8+ characters> \
.venv/bin/python scripts/guide_demo_seed.py
#    Expect the last lines (ids will differ on your laptop — the
#    level, status and counts are what matter):
#      clinic report: 201 (TEST, Pune Dengue 60 cases, 2026-12-26)
#      alert: level=Urgent status=new created=True is_test=True
#      live view rows: 8984 (must stay 8984) | test rows: 0
#    The script also creates the demo sign-in: username guide-demo,
#    password = your GUIDE_DEMO_PASSWORD. Demo-only login, never a
#    real account. Re-running it replays the same report and joins the
#    same open alert — it never duplicates either.

# 4. Quick check the live data is untouched:
curl -s http://127.0.0.1:8000/data-status
#    Expect: "data_ends": "2022-05-16", "database_mode": "postgres",
#    "live_feed": {"status": "not_available", ...}
```

If step 2 or 3 fails, stop and fix it before the meeting — do not
improvise in front of the guide. The screenshots in §6 are the backup:
if the live forecast will not load, show screenshot 75 instead and say
so.

## 1. Say this first: there is no COVID demo, and why

Say it before he asks. The dataset has **no COVID / corona rows at all**.
Checked live from the file itself (`data/epiclim_clean.csv`, 8,984 rows):

| Disease | Rows |
|---|---|
| Acute Diarrhoeal Disease | 5,127 |
| Dengue | 1,634 |
| Chikungunya | 734 |
| Cholera | 668 |
| Malaria | 545 |
| Acute Encephalitis Syndrome | 111 |
| Acute Gastroenteritis | 101 |
| Dengue + Chikungunya | 60 |
| Dengue + Malaria | 3 |
| Fever of unknown origin | 1 |

The word "COVID" appears nowhere as data in the repo. The only mentions
are notes, not rows: "COVID disrupted reporting in 2020" (2020 has only
151 rows), a COVID-19 tailpiece the IDSP parser skips, and a Goa COVID
bulletin picture in the India-systems comparison document. The Nipah
history file (`data/nipah_outbreaks_india.csv`) has no COVID rows either,
and there are no IDSP PDFs in the repo to draw COVID numbers from.

**So a COVID prediction demo would need COVID data the project does not
have, and this pack does not build a fake one.** What the data *can*
prove is shown instead — three real prediction demos below.

## 2. Demo 1 — the backtest: what the model could do in 2021

**What to open:** `docs/FORECAST-RESULTS.md` §5, or
`build/notebooks/stage2_results.json`. No clicking needed — read the
numbers out.

**Say:** "We trained on everything up to 2020 and tested on 2021, the way
you would test any forecast — the model never saw 2021 while training."

Real numbers (model `hgb_outbreak_prob_v1`, gradient boosting; test =
all 1,796 district-disease pairs, 52 weeks of 2021, 93,392 test rows,
678 real reported outbreaks):

| Model | PR-AUC | Brier | Recall@20 | Precision@20 |
|---|---|---|---|---|
| **hgb_outbreak_prob_v1** | **0.0649** | **0.0070** | **0.177** | **0.115** |
| Always predict "no outbreak" | 0.0073 | 0.0073 | 0.010 | 0.007 |
| Last week's report | 0.0150 | 0.0102 | 0.071 | 0.046 |
| Same-season rate | 0.0107 | 0.0077 | 0.034 | 0.022 |

Pooled across all five backtest years (2018–2022, 413,080 test rows,
3,552 real outbreaks): **PR-AUC 0.0476, Brier 0.0084, recall@20 0.122,
precision@20 0.087.**

**Say the honest line:** "It beats every baseline at every year, but the
absolute skill is low. At 20 alerts a week, about 1 in 11 alerts is
followed by a real reported outbreak, and it catches about 1 in 8 real
outbreaks. A random ranker would score PR-AUC 0.0086 — we score 0.048,
about five times better than chance, but most top-ranked pairs still do
not report an outbreak."

**And the comparison with the old models** (Maharashtra dengue, case
counts per week — the Day 1 / Day 2 task): Prophet 2021 MAE **14.1** vs
predicting zero **8.94**; 2022 Prophet 5.9 vs zero 2.65. "Prophet and
XGBoost lost to predicting zero, so the product does not use them for
forecasting any more. The new model predicts a *probability of a
reported outbreak*, not case counts — a different, honest task."

Note: the backtest covers **all** district-diseases, not Maharashtra
dengue alone. There is no Maharashtra-dengue-only backtest for the
probability model — do not claim one.

## 3. Demo 2 — the future prediction from the latest date

**What to run (terminal, or just show the screenshot):**

```bash
curl -s "http://127.0.0.1:8000/forecast2?top=5"
```

**Expect — real output from the live run on 26 Dec 2026** (forecast
from 13 Jun 2022, next 2 weeks, probability of a REPORTED outbreak):

| # | District | Disease | Probability |
|---|---|---|---|
| 1 | Maharashtra, Nagpur | Acute Diarrhoeal Disease | 0.2153 |
| 2 | Jharkhand, West Singhbhum | Acute Diarrhoeal Disease | 0.2006 |
| 3 | Chhattisgarh, Balod | Acute Diarrhoeal Disease | 0.1900 |
| 4 | Karnataka, Kalaburagi | Acute Diarrhoeal Disease | 0.1820 |
| 5 | Madhya Pradesh, Morena | Acute Diarrhoeal Disease | 0.1777 |

**Label it exactly like this when you show it:** "Forecast from
13 Jun 2022, next 2 weeks, probability of a REPORTED outbreak." Then
add: "These are June 2022 probabilities. They are stale by
construction — the data ends there, so nothing here is a prediction
about today."

**One warning:** if you re-run the training on your laptop, the top 5
may come out in a slightly different order. The same data retrained
gave Morena 0.1923 first on an earlier run, and Nagpur 0.2153 first on
this run — the top probabilities all sit close together (0.18–0.22),
so the model cannot separate the top districts confidently. That is
itself evidence of the low skill in Demo 1. Quote the numbers from
*your* live run, not from memory — re-run the curl above on the day.

**Then open the map (screenshot 74):** Home page, disease Dengue,
"Week of 13 Jun 2022 · 345 districts reporting". Colours are the same
forecast: red = high, amber = watch, green = low, grey = no data.
Click **"View live map ↓"** first — it collapses the hero band so the
map fills the screen.

**Then the district panel (screenshot 76):** change the disease picker
to **Acute Diarrhoeal Disease** and click **Kalaburagi, Karnataka** on
the map (south India, below Maharashtra). Expect: "High — act now",
"Outbreak probability 0.18 for Acute Diarrhoeal Disease in the 2 weeks
from 2022-06-13", a plain-words list of *why* (most recent report
30 May 2022, 16 cases; 24 weeks since the previous report; same-season
rate 14%), a real 12-week trend chart ("391 cases in 12 weeks"), and
"STALE — 13 Jun 2022 (1657d ago)". The panel also says honestly when
there is no data: some districts show "Trend not available" instead of
a chart, and beds say "No hospital has reported free beds" — no bed
number is ever invented.

## 4. Demo 3 — a live alert, from a TEST clinic report

**What to do, in order (the TEST report is already seeded by §0 step 3):**

1. Click **Alerts** in the top nav. Expect exactly **one** alert
   (screenshot 77):
   - **Pune, Maharashtra — Dengue, High, Active, 26 Dec 2026**
   - "TEST: clinic reported 60 Dengue cases on 2026-12-26, above the
     fixed threshold of 50 (no facility history yet). TEST data only."
   - "60 cases vs threshold 50 · Delivery status not reported"
   - Buttons: Acknowledge / Investigate / False alarm / Close.
2. Say: "This is a TEST report I filed today — 60 dengue cases from a
   Pune clinic. It is labelled TEST everywhere, and no SMS or email
   went out: the providers are in test mode and no recipients are
   configured. The outbox is empty — I checked."
3. Click **Acknowledge**. Expect the button to disappear and the status
   to change — the status shown is the server's, not the browser's.
4. Click **Close**, confirm in the pop-up. Expect the toast
   "Alert closed on the server." and the card to read **Closed**
   (screenshot 78). The audit trail on the server reads
   created → acknowledge → close, actor guide-demo.
5. Prove the TEST stayed out of live data (terminal):

```bash
# live view must still read 8984 — TEST rows never appear in it
sudo -n -u postgres psql -d epidemic_tracker -tAc \
  "SELECT count(*) FROM v_disease_reports_live;"
# Expect: 8984
```

**Why 60 cases fired Urgent:** the alert rule is ≥ 50 cases/day and
≥ 5× baseline; with no facility history the fixed count of 50 is used
on its own and the reason says so. The thresholds are admin defaults,
not measured science — an admin can change them without a code change.

## 5. Data-status — show the freshness honestly

Click **Admin** (screenshot 79). Under "Data freshness and errors"
(source: `GET /data-status`):

- **Data ends: 16 May 2022**
- **Latest Maharashtra dengue week: 16 May 2022**
- **Database mode: postgres**
- **Live: not_available** — "No public machine-readable live weekly
  district feed exists. IHIP (the live IDSP system) is login-only…"

**Two dates — say both, do not mix them up:** the "Data ends" line is
the last *Maharashtra dengue* week (16 May 2022). The newest report in
the whole file is **13 Jun 2022** (15 rows that week, other diseases).
Checked by SQL: `SELECT max(report_date) FROM v_disease_reports_live;`
→ `2022-06-13`. So: the file ends 13 Jun 2022; Maharashtra dengue ends
16 May 2022; either way, there is no data after June 2022.

**Say why the IDSP backfill matters:** "The newest data is June 2022
because the IDSP weekly PDFs return 403 to direct download — 0 weeks
imported out of 237 in scope. Until a health authority downloads the
PDFs in a browser and uploads them, every forecast is a June 2022
forecast. That is the single biggest limit, and it is a data-access
problem, not a model problem."

## 6. Screenshots — what each one shows

All taken live on 26 Dec 2026 against the native stack (fresh
PostgreSQL 16, 8,984 rows). Shots 74, 76–79 are real app screenshots;
75 is a rendering of the verbatim live API response, labelled as such
in the image. Numbers 74–79 continue the sequence in
`docs/UI-SCREENSHOTS.md`.

| File | Caption — what it shows, and what it does NOT prove |
|---|---|
| `docs/screenshots/74-home-map-guide-demo.png` | Home map, Dengue, week of 13 Jun 2022, 345 districts reporting (of 786 district shapes on the map; the database holds 795 districts — the map shapes are the BharAtlas 2026 set, 786 districts, so 9 districts have data but no shape). Red = high, amber = watch, green = low, grey = no data. Right side: Nipah / AES cluster watch — Bhandara, Maharashtra, 7 Oct 2019, 4 cases, "investigate", **not** confirmed Nipah. What it does NOT prove: the colours are June 2022 risk, not today. Logged out, so the alert feed shows the logged-out fallback. |
| `docs/screenshots/75-forecast-top5-guide-demo.png` | Terminal rendering of the live `GET /forecast2?top=5` response, 26 Dec 2026: Nagpur 0.2153, West Singhbhum 0.2006, Balod 0.1900, Kalaburagi 0.1820, Morena 0.1777 — all Acute Diarrhoeal Disease, as of 13 Jun 2022, next 2 weeks, probability of a REPORTED outbreak. What it does NOT prove: these are not case counts, not "will outbreak", and not current — June 2022, stale by construction. |
| `docs/screenshots/76-district-panel-guide-demo.png` | District panel for **Kalaburagi, Karnataka** (top-5 #4), Acute Diarrhoeal Disease: "High — act now", outbreak probability 0.18, plain-words reasons (most recent report 30 May 2022, 16 cases; 24 weeks since the previous report), a real 12-week trend chart (391 cases in 12 weeks, source EpiClim IDSP reports, 2022-05-30), and "STALE — 13 Jun 2022 (1657d ago)". What it does NOT prove: 0.18 means an 18% chance of a *reported* outbreak in 2 weeks — about 1 in 5, not a certainty. Beds are not shown here because no hospital has reported free beds for this district. |
| `docs/screenshots/77-alert-test-guide-demo.png` | Alerts screen, signed in as guide-demo (admin): the single TEST alert — Pune, Maharashtra, Dengue, High, Active, 26 Dec 2026: "TEST: clinic reported 60 Dengue cases on 2026-12-26, above the fixed threshold of 50… TEST data only." "60 cases vs threshold 50 · Delivery status not reported." What it does NOT prove: this is **not a real outbreak** — it is a test report filed today to show the alert firing. No SMS or email was sent. |
| `docs/screenshots/78-alert-closed-guide-demo.png` | Same alert after Acknowledge → Close: status **Closed**, toast "Alert closed on the server." What it proves: the acknowledge/close round-trip is saved on the server (audit: created → acknowledge → close). What it does NOT prove: closing a test alert means nothing about real disease — it only closes the test. |
| `docs/screenshots/79-data-status-guide-demo.png` | Admin screen, "Data freshness and errors" (source: `GET /data-status`): Data ends 16 May 2022, latest Maharashtra dengue week 16 May 2022, database mode postgres, live feed not_available. What it does NOT prove: it does **not** mean the newest data overall is 16 May — the newest row in the file is 13 Jun 2022 (see §5). The "Data ends" line is the Maharashtra-dengue figure only. |

## 7. What to say to the guide (one page, short lines)

Read this out loud, in your own words. Do not memorise it word for
word — understand it, then say it your way.

**What the system predicts:**

- "It predicts the probability of a *reported* outbreak in the next
  two weeks — for each district and disease."
- "Reported means a report was filed. A week with no report means
  unknown, never zero."
- "It does not predict how many cases. The old Prophet model tried
  that and lost to predicting zero, so we stopped using it."
- "From 13 June 2022, the highest probability anywhere was Nagpur,
  diarrhoeal disease, 0.22 — about one chance in five."

**What it cannot predict:**

- "COVID — it is not in the dataset. There are no corona rows at all,
  so I will not show you a COVID prediction. That would be fake."
- "Nipah — only 11 outbreaks in the whole history, too few to
  forecast. Nipah is an event watch only: AES clusters that jump
  above baseline get flagged for investigation. A flag means
  investigate, not Nipah confirmed."
- "Anything after June 2022 — there is no data. The newest report is
  13 June 2022. Everything after that is unknown until IDSP data is
  uploaded."

**How good it is, honestly:**

- "In the 2021 backtest it beat every baseline, but the absolute skill
  is low — about 1 in 11 alerts is followed by a real reported
  outbreak. It is a ranking aid for an officer, not a diagnosis."
- "A retrain on the same data re-ranks the top five slightly. The
  probabilities are all close together, so I quote the live run, not a
  fixed list."

**Why the IDSP backfill matters:**

- "The system is built to take live weekly data — a clinic report, an
  IHIP export — but the public IDSP PDFs block direct download, so
  zero weeks have been imported. The code, the alerts and the map all
  work; what is missing is the live feed, and that needs a health
  authority with IHIP access."

**What is still not done:**

- "SMS and email are in test mode only — nothing real has been sent,
  no DLT approval, no recipients configured."
- "No hospital has reported free beds yet, so the beds panel honestly
  says so instead of inventing a number."
- "The old login routes are still live next to the new ones, and the
  clinic caller check is still a placeholder — both must be replaced
  before any real pilot."

## 8. If something fails live

- **Forecast / map stuck on "Loading risk data…"** — the model is
  still training after a restart. Wait; do not restart the backend.
  If it will not finish, show screenshot 75 and say the training is
  still running.
- **Backend not reachable** — show screenshots 74–79 and say the
  screenshots are from the verified run on 26 Dec 2026. Then restart
  with `./stop_native.sh` and `./start_native.sh` and warm the
  forecast again (§0 step 2).
- **Alert does not appear** — re-run `scripts/guide_demo_seed.py`
  (§0 step 3). It replays the same report and re-opens the same
  alert; it never duplicates either. Then refresh the Alerts page.
- **Top-5 order differs from this pack** — expected (see §3). Quote
  your live numbers; do not read the pack's numbers over a different
  live screen.

## Appendix — verification record (26 Dec 2026)

- Fresh database `epidemic_guide_demo`: 9 migrations applied
  (`001_init`–`006`, `008`, `009`, `010`; no `007` exists),
  load 8,984 rows / 796,427 cases, md5
  `0e89a886ad162a9a136ad761259dbbe4`, live view 8,984, max date
  2022-06-13.
- `GET /forecast2?top=5` live: 200, as_of 2022-06-13, top-5 as in §3.
  Re-read from cache: identical. Retrain note: an earlier run on the
  same data gave Morena 0.1923 first (matching the recorded Stage 2
  top-10 in `docs/FORECAST-RESULTS.md` §8 and `stage2_results.json`);
  this run gave Nagpur 0.2153 first. Same data, slightly different
  ranking — reported, not hidden.
- `GET /data-status` live: data_ends 2022-05-16, database postgres,
  live feed not_available, SMS mock / not_configured, email
  not_configured.
- `GET /api/v2/risk-map?disease=Dengue` live: 345 districts,
  as_of 2022-06-13. `GET /trend?state=Maharashtra&disease=Dengue`:
  10,548 total cases. `GET /nipah/clusters`: 44 clusters.
- Demo TEST alert (demo DB): clinic report id 1 (Pune, Dengue, 60
  cases, 2026-12-26, is_test=true) → alert id 1, Urgent, TEST →
  acknowledge → close, audit created/acknowledge/close, actor
  guide-demo. Outbox rows: 0 — nothing sent. Live view stayed 8,984
  throughout; test disease rows: 0.
- Backtest numbers re-read from `build/notebooks/stage2_results.json`
  (not re-run): 2021 origin PR-AUC 0.0649 / recall@20 0.177 /
  precision@20 0.115; pooled PR-AUC 0.0476 / recall@20 0.122 /
  precision@20 0.087.
- COVID check: disease counts read live from the CSV (table in §1);
  `grep -ri covid data/ docs/ build/backend/` finds only mentions
  (reporting disruption, parser tailpiece, comparison-doc picture) —
  no COVID case rows anywhere in the repo.
- Screenshots 74–79 listed in `docs/UI-SCREENSHOTS.md`. Demo seed
  script: `scripts/guide_demo_seed.py` (committed). Demo-only login
  `guide-demo` exists in the sandbox `users.json` only; the demo
  database `epidemic_guide_demo` is sandbox-only. Neither is in the
  repo, and the demo backend (8003) / frontend (5175) were stopped
  after the screenshots.
