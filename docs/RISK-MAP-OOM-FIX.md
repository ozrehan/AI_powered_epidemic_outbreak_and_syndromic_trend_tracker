# Risk-map OOM fix — 27 December 2026

## What happened on Render

Every call to `GET /api/v2/risk-map` returned 502 and killed the
backend. Render Events, 27 Dec 2026: "Ran out of memory (used over
512MB)" at 6:57, 7:15, 7:17, 7:19, 7:21 and 7:24 PM, each followed
by "Service recovered". The frontend showed "Risk colours not
available — the risk-map service did not answer. Districts are
shown grey (no data), not safe". `/forecast2` failed the same way
(502 timeout). Light endpoints (`/trend`, `/data-status`,
`/api/v2/outbreaks`, `/api/v2/syndromes`) kept working after each
recovery.

## Root cause — measured, not guessed

`build/backend/main.py` `_ensure_forecast_cache()` trained the HGB
model on every cold call: `forecast2.predict_next_2_weeks()` →
`build_features()` over all 703 Monday origins × 1,796
district-disease pairs, then `train_model()` (300 iterations).

Measured 27 Dec 2026 in the sandbox (same data, 8,984 rows):

| Step | Peak RSS | Time |
|---|---|---|
| Load reports (8,984 rows, 1,796 pairs) | 72 MB | 0.1 s |
| `build_features` full grid — 1,262,588 rows × 26 cols | 687 MB | 8.3 s |
| After filtering to known targets (1,258,996 rows) | 784 MB | — |
| HGB fit, 300 iterations | **1,031 MB** | 85.3 s |

Render's free tier allows 512 MB. The training alone peaks at
twice that, before the FastAPI process itself (~100–150 MB) is
counted. The OOM was guaranteed, not intermittent. The cache
(`_forecast_cache`, keyed by as_of) only helped *after* one call
had already survived training — on Render, no call ever did.

## The fix — precompute once, serve from disk, never train on a request

The training is a one-off, deterministic computation on static
data (newest case data 2022-06-13). So it is done offline, once:

- `scripts/precompute_forecast.py` — runs the exact full v1
  training (`forecast2.predict_next_2_weeks`) and writes
  `build/backend/data/forecast_hgb_v1.json` (1,796 pairs, 1.1 MB).
  Verified output: top forecast Morena, Madhya Pradesh, Acute
  Diarrhoeal Disease, 0.1923 — the same top-5 as the guide demo.
- `build/backend/forecast2.py` — `save_precomputed_forecast()` /
  `load_precomputed_forecast()`; also fixed `load_reports()` reading
  the CSV twice.
- `build/backend/main.py` — `_ensure_forecast_cache()` rewritten:
  cheap freshness check first (`SELECT MAX(report_date), COUNT(*)`,
  one aggregate query, no full load), then loads the JSON file in
  milliseconds when the database's as_of date and row count match
  the file's metadata. It never trains on a request.
- If the database has newer data than the file, the file is still
  served but labelled stale in the response `note` ("Precomputed
  forecast … as of 2022-06-13 — the database has newer data, so
  these probabilities are stale; re-run
  scripts/precompute_forecast.py and redeploy"). A stale map is
  honest; a crashed backend is not. The admin-only
  `POST /alerts/v2/check-forecast` refuses to raise alerts from a
  stale forecast.
- If no precomputed file exists, the endpoints answer
  "not_computed" instead of crashing.

Response shape is unchanged: same fields, same field names, same
levels (high ≥ 0.10, watch ≥ 0.05, low below). Only the `note`
field now says how the numbers were produced. The frontend was
not touched.

## What was NOT used, and why

A lighter re-training was measured (every-4th-week origins, 176
origins, 316,096 rows, float32, 150 iterations): 397 MB peak,
6.5 s. But its probabilities differ sharply from the full model
(max 0.3319 vs 0.1923, different top-5), so shipping it as
`hgb_outbreak_prob_v1` with the quoted backtest (PR-AUC 0.048)
would have been dishonest. It is not used.

## Regenerating after the data changes

When the case data changes (new as_of, e.g. after an IHIP
export), on a machine with ≥ 2 GB free RAM:

```
python3 scripts/precompute_forecast.py
git add build/backend/data/forecast_hgb_v1.json
git commit -m "Regenerate precomputed forecast (as of <new date>)"
git push origin master
```

Then redeploy on Render. Do NOT run this script on Render —
Shell is paid-only and the free instance would OOM the same way.

## Verification (27 Dec 2026, sandbox)

Fresh PostgreSQL 16, 8,984 rows, MD5
`0e89a886ad162a9a136ad761259dbbe4`, 433 infrastructure rows.
Backend run under a hard 512 MB cap
(`systemd-run --scope -p MemoryMax=512M`, the Render free-tier
limit), all endpoints called live:

| Check | Result |
|---|---|
| `/api/v2/risk-map?disease=Dengue`, call 1 | 200, 0.07 s, 345 districts, week 2022-06-13 |
| Same, calls 2 and 3 (cache) | 200, 0.02 s each, identical districts |
| `/api/v2/risk-map` (all diseases) | 200, 0.04 s, 795 districts |
| `/forecast2?top=5` | 200, 0.01 s, top Morena ADD 0.1923 |
| `/forecast2` (full, top 20) | 200, 0.01 s |
| `/trend` Maharashtra Dengue | 200, 0.02 s, total 10,548 |
| `/data-status` | 200, 0.02 s |
| `/api/v2/outbreaks` | 200, 0.29 s, count 44 |
| `/api/v2/syndromes` | 200, 0.01 s, Diarrhoeal 5,896 / Febrile 2,977 / AES 111 |
| Whole backend process, peak RSS (VmHWM) under the cap | **156 MB** (was 1,031 MB for training alone) |
| Server still alive + healthy after all calls | yes, `/health` 200 |

Stale fallback, tested live: a test row dated 2022-06-20 was
inserted, then deleted. With it present, risk-map and
`/forecast2` both returned 200 with the stale note ("the
database has newer data, so these probabilities are stale;
re-run scripts/precompute_forecast.py and redeploy"). After
deletion the row count was back to 8,984 and the note back to
fresh. No test row remains in any database.

Tests: `test_title_features.py` 5 passed;
`test_alerts.py` + `test_bed_alerts.py` 53 passed;
`test_hardening.py` 30 passed; `db/tests/` 11 passed, 3 skipped.
Old path, for comparison: `build_features` 687 MB,
HGB fit 1,031 MB peak, 85 s — measured the same day, same data.
Frontend not touched; no frontend rebuild needed.
