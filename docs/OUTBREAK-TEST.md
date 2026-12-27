# Outbreak test — TEST week 2026-12-14 (synthetic, NOT real cases)

**Date of test:** Thursday 24 December 2026, 23:13–23:30 IST (17:45–18:00 UTC)
**Tested by:** Muse, in this sandbox (Linux, no Docker, no Postgres)
**Mode:** CSV-fallback (`GET /` → `database_mode: csv-fallback`, `prophet_installed: true`)

> **Everything on this page is synthetic TEST data.** No real dengue cases
> were reported in Maharashtra in the week of 2026-12-14. The real data
> ends 2022-05-16. Never cite the 180 cases, or anything derived from this
> file, as a real figure — not in any report.

## 1. TEST file created

`build/backend/test_outbreak_recent_week.csv` — 12 rows, 5 weeks, all rows
carry `source = TEST_SYNTHETIC`.

**High week — Monday 2026-12-14, Maharashtra, Dengue: 180 cases**

| District | Cases |
|---|---|
| Pune | 42 |
| Nagpur | 33 |
| Thane | 27 |
| Nashik | 22 |
| Aurangabad | 18 |
| Kolhapur | 15 |
| Satara | 13 |
| Ahmednagar | 10 |
| **Total** | **180** |

District coordinates, rain and temperature values reuse the style of the
earlier `test_ingest_high_week.csv` (120 cases, week 2022-05-23).

**Baseline weeks (also TEST, Pune only) — why they are in the file:**
2026-11-16: 8, 2026-11-23: 11, 2026-11-30: 9, 2026-12-07: 12
(40 cases total, prior-4-week average 10.0, threshold 20.0).
A file with ONLY the 2026-12-14 week cannot raise an alert: real data ends
May 2022, so the 4-year gap is zero-filled weeks with no weather, and
`xgboost_check` raises "The latest week has no complete lag features",
which makes `POST /alerts/check` save no alert and
`GET /alerts/xgboost-check` return 400. Raising the case count cannot fix
that — the model needs prior-week weather. The baseline weeks supply it.
They are labelled `TEST_SYNTHETIC` like the rest of the file.

**No literal `#` comment line in the CSV:** `ingest.py` reads row 1 as the
header, so a comment line would fail ingest (400, missing columns). TEST
labelling is the file name, the `source = TEST_SYNTHETIC` column on every
row, and this page. Note the `source` column is dropped when stored —
ingest reindexes to the canonical columns — so the file itself carries the
label, not the stored rows.

## 2. Ingest — `POST /ingest`

| | |
|---|---|
| Rows added | **12** |
| Rows rejected | 0 |
| New latest date | **2026-12-14** |
| States / districts | Maharashtra / Ahmednagar, Aurangabad, Kolhapur, Nagpur, Nashik, Pune, Satara, Thane |
| Stored in | `data/epiclim_ingested.csv` (real file untouched) |
| Database mode | csv-fallback |

## 3. Trend — `GET /trend?state=Maharashtra&disease=Dengue`

| | Before ingest | After ingest |
|---|---|---|
| Total cases | **10,548** | **10,768** (+220: 180 high week + 40 baseline) |
| Weeks available | 662 | 901 |
| Last week | 2022-05-16: 33 cases | **2026-12-14: 180 cases** |

Last 6 weeks after ingest: 2026-11-09: 0, 2026-11-16: 8, 2026-11-23: 11,
2026-11-30: 9, 2026-12-07: 12, 2026-12-14: 180.

## 4. Alert check — `POST /alerts/check`

**Alert fired: YES — alert id 1**, saved 2026-12-24T17:45:39Z,
`GET /alerts` confirms it.

- **Forecast rule: did NOT cross.** Recent-4-week average 53.0 (the 180
  week pulls it up), so forecast threshold 106.0. Biggest Prophet forecast
  week **-12.1 cases** (week of 2026-01-26) — far below 106.0.
  Forecast weeks: 2026-01-05: -19.5, 2026-01-12: -16.6, 2026-01-19: -12.5,
  2026-01-26: -12.1. (Forecast weeks moved from Jan 2022 to Jan 2026
  because the data now ends in 2026 — Prophet trains on years before the
  last year, so training now ends 2025-12-29. Expected consequence of
  adding a 2026 week; the Day 1 Jan-2022 numbers are unchanged in the
  notebooks.)
- **Observed-surge rule: CROSSED — this is what fired the alert.**
  Latest week **180 cases** vs prior-4-week average **10.0**, threshold
  **20.0** (2x). Alert id 1, alert_date 2026-12-14, forecast_cases 180.0,
  threshold 20.0.
- Message: "Surge alert: Dengue in Maharashtra reached 180 cases in the
  week of 2026-12-14, above the threshold of 20.0 (2x the prior-4-week
  average of 10.0)."

## 5. XGBoost check — `GET /alerts/xgboost-check`

- Alert raised: **true** (same observed-surge numbers as above).
- **XGBoost predicted -1.9 cases vs actual 180** — it UNDER-predicted the
  surge by ~182 cases. (A negative prediction means "about zero cases";
  the model was trained on data up to 2021 and had never seen a jump like
  this. Same honest miss as the 120-case TEST week, where it predicted
  12.1. XGBoost stays a second opinion; Prophet stays the main forecaster.)
- Explanation method: `shap.TreeExplainer`, SHAP base value 28.5.
- Top-3 SHAP reasons:
  1. **cases last week** (`y_lag1`): 12 cases, **-11.74 cases** — pulled
     the prediction down.
  2. **the month** (`month`): December, **-8.86 cases** — pulled the
     prediction down.
  3. **rain last week** (`preci_lag1`): 0.020, **-4.5 cases** — pulled
     the prediction down.
- Reason string on the saved alert: "Cases jumped to 180 in the week of
  2026-12-14, vs an average of 10.0 in the 4 weeks before (threshold
  20.0). XGBoost predicted -1.9 cases for that week (actual 180).
  Strongest driver: cases last week was 12 cases, which pulled the
  prediction down by 11.74 cases."

## 6. Email alert — NOT SENT (blocked, zero emails sent)

- Gmail: **not connected** (`gmail status` → `not_connected`,
  connect URL `https://agent.meta.ai/connectors/connect/gmail`).
- Muse Mail fallback: **no Muse Mail inbox exists** — the handoff
  failed with "this account has no Muse Mail inbox, so nothing was
  handed off".
- **No email was sent.** Nothing to report as sent; do not claim otherwise.
- To finish this step: connect Gmail (or set up a Muse Mail inbox) and
  send ONE email to the alert recipient address with subject starting
  `TEST ALERT —` and the numbers from sections 4–5 above, stating clearly
  the data is synthetic test data, NOT real cases.

## 7. Real data untouched

`data/epiclim_clean.csv` md5 **before:** `0e89a886ad162a9a136ad761259dbbe4`
(md5 **after:** same `0e89a886ad162a9a136ad761259dbbe4`) — unchanged.
The md5 matches the value recorded in `docs/FINAL-TEST.md`.

## 8. Reset (back to real data only)

Stop the server, then delete `data/epiclim_ingested.csv` and
`build/backend/alerts.json`, then restart. The real file is never touched
by ingest, so nothing else needs undoing.

## 9. Exact commands used (Linux sandbox — repeat on Windows below)

```bash
# 1. Use the existing venv (already had fastapi/prophet/xgboost/shap;
#    a fresh `python -m venv` + pip install was NOT needed here)
~/.venv-day1/bin/uvicorn main:app --port 8000
#    (run from build/backend/; server kept running in background)

# 2. Baseline trend (before ingest)
curl -s "http://127.0.0.1:8000/trend?state=Maharashtra&disease=Dengue&weeks=1"

# 3. Ingest the TEST file
curl -s -X POST "http://127.0.0.1:8000/ingest" -F "file=@test_outbreak_recent_week.csv"

# 4. Trend after ingest
curl -s "http://127.0.0.1:8000/trend?state=Maharashtra&disease=Dengue&weeks=6"

# 5. XGBoost check + alert check (this order; the alert check also
#    re-runs the XGBoost check inside it)
curl -s "http://127.0.0.1:8000/alerts/xgboost-check?state=Maharashtra&disease=Dengue"
curl -s -X POST "http://127.0.0.1:8000/alerts/check?state=Maharashtra&disease=Dengue"

# 6. Confirm the saved alert
curl -s "http://127.0.0.1:8000/alerts?state=Maharashtra&disease=Dengue"

# 7. Real file unchanged?
md5sum ../../data/epiclim_clean.csv   # from build/backend/
```

### Same steps on Windows (VS Code terminal, PowerShell)

```powershell
cd iomp-project\build\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
# New terminal, same folder:
curl.exe "http://127.0.0.1:8000/trend?state=Maharashtra&disease=Dengue&weeks=1"
curl.exe -X POST "http://127.0.0.1:8000/ingest" -F "file=@test_outbreak_recent_week.csv"
curl.exe "http://127.0.0.1:8000/trend?state=Maharashtra&disease=Dengue&weeks=6"
curl.exe "http://127.0.0.1:8000/alerts/xgboost-check?state=Maharashtra&disease=Dengue"
curl.exe -X POST "http://127.0.0.1:8000/alerts/check?state=Maharashtra&disease=Dengue"
curl.exe "http://127.0.0.1:8000/alerts?state=Maharashtra&disease=Dengue"
certutil -hashfile ..\..\data\epiclim_clean.csv MD5
```

Notes for Windows: first Prophet fit downloads/builds CmdStan and takes a
few minutes (needs internet) — the first `/forecast` or `/alerts/check`
call is slow, later ones are fast (model is cached). `curl.exe` (not
bare `curl`) avoids PowerShell's `curl` alias. First run of
`pip install -r requirements.txt` also takes several minutes (prophet,
xgboost, shap); in this sandbox the existing `~/.venv-day1` already had
them, so no install was needed here.
