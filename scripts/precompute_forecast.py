#!/usr/bin/env python3
"""Precompute the Stage 2 forecast once, offline — Render OOM fix.

Why this exists (27 Dec 2026): the full v1 training path
(forecast2.predict_next_2_weeks) peaks at 1,031 MB RSS — a
1,262,588-row feature frame (687 MB) plus a 300-iteration HGB fit.
Render's free tier allows 512 MB, so every /api/v2/risk-map and
/forecast2 call was OOM-killed (502) and the frontend showed the
map grey. The training is a one-off, deterministic computation on
static data (newest case data 2022-06-13), so it is done HERE, on a
machine with enough memory, and the exact probabilities + reasons
are shipped as build/backend/data/forecast_hgb_v1.json. The backend
serves that file in milliseconds and never trains on a request.

Usage (repo root):
    python3 scripts/precompute_forecast.py
    # optional: python3 scripts/precompute_forecast.py path/to/other.csv
Re-run this and commit the new JSON whenever the case data changes
(new as_of date, e.g. after an IHIP export). Do NOT run it on
Render — Render Shell is paid-only and the free instance would
OOM the same way.

What it checks: the input file's MD5 is stored in the JSON, and
the backend only serves the file when the database's as_of date
and row count match it. The top-5 probabilities are printed so
they can be compared with docs/FORECAST-RESULTS.md
(Morena ADD 0.1923 first, as of 2022-06-13).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build" / "backend"))

import forecast2 as f2


def main() -> int:
    csv_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "epiclim_clean.csv"
    md5 = f2.file_md5(csv_path)
    print(f"input: {csv_path}  md5={md5}")
    reports = f2.load_reports(csv_path)
    print(f"reports: {len(reports)} rows, {reports['pair'].nunique()} pairs, "
          f"as_of={reports['week'].max().date()}")
    forecasts = f2.predict_next_2_weeks(reports)
    print(f"forecasts: {len(forecasts)} rows, "
          f"max probability={forecasts['probability'].max():.4f}")
    for r in forecasts.head(5).itertuples():
        print(f"  {r.probability:.4f}  {r.district}, {r.state_ut}, {r.disease}")
    out = ROOT / "build" / "backend" / "data" / "forecast_hgb_v1.json"
    meta = f2.save_precomputed_forecast(forecasts, out, md5)
    meta["n_reported_rows"] = len(reports)
    # Re-write with the row count filled in.
    import json
    payload = json.loads(out.read_text(encoding="utf-8"))
    payload["meta"] = meta
    out.write_text(json.dumps(payload), encoding="utf-8")
    print(f"wrote: {out}  ({out.stat().st_size} bytes)")
    print(f"meta: model={meta['model']} as_of={meta['as_of_date']} "
          f"n_pairs={meta['n_pairs']} n_reported_rows={meta['n_reported_rows']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
