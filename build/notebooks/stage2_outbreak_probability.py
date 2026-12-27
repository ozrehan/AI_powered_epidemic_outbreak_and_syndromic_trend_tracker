"""Stage 2 backtest — rolling-origin evaluation of outbreak-probability models.

Target: P(at least one REPORTED row for the district-disease in the next
2 weeks). A missing week means UNKNOWN, never zero — features describe the
reporting record only (see build/backend/forecast2.py).

Backtest: yearly origins 2018-01-01 .. 2022-01-01. For each origin:
  * train = all feature rows with forecast_week + 2 weeks <= origin
    (features use reports <= forecast_week only, so no future leakage);
  * test  = feature rows with origin <= forecast_week < origin + 52 weeks
    and a knowable target (forecast_week + 2 weeks <= last data date).
Models: gradient boosting (HistGradientBoostingClassifier) vs three
baselines — (a) always "no outbreak", (b) outbreak last week,
(c) same-season historical rate.
Operating point: top 20 district-diseases per week by score (fixed).

Run:  python build/notebooks/stage2_outbreak_probability.py
Needs: pandas, scikit-learn (installed in /tmp/stage2_venv for this run).
Writes: build/notebooks/stage2_results.json (machine-readable results).
Prints the full results table, which is pasted into docs/FORECAST-RESULTS.md.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import forecast2 as f2

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "epiclim_clean.csv"
OUT_JSON = Path(__file__).resolve().parent / "stage2_results.json"

ORIGINS = ["2018-01-01", "2019-01-01", "2020-01-01", "2021-01-01", "2022-01-01"]
ALERTS_PER_WEEK = f2.ALERTS_PER_WEEK


def topk_recall_precision(
    df: pd.DataFrame, score_col: str, k: int = ALERTS_PER_WEEK
) -> tuple[float, float, int]:
    """Recall / precision at a fixed number of alerts per week.

    Each forecast week, take the top-k rows by score (ties broken by
    pair name for determinism). Precision = TP / alerts issued,
    recall = TP / all positives. Returns (recall, precision, n_alerts).
    """
    tp = 0
    n_alerts = 0
    n_pos = int(df["target"].sum())
    for _, week_df in df.groupby("forecast_week"):
        top = week_df.sort_values(
            [score_col, "pair"], ascending=[False, True]
        ).head(k)
        tp += int(top["target"].sum())
        n_alerts += len(top)
    precision = tp / n_alerts if n_alerts else 0.0
    recall = tp / n_pos if n_pos else float("nan")
    return recall, precision, n_alerts


def evaluate(df: pd.DataFrame, score: np.ndarray, name: str) -> dict:
    """PR-AUC, Brier, recall/precision at top-k for one scored test set."""
    y = df["target"].astype(int).to_numpy()
    out = {"model": name}
    if len(np.unique(score)) < 2:
        # Constant score (e.g. always-zero baseline): PR-AUC is undefined;
        # a random ranker scores the prevalence. Report prevalence instead
        # and mark it as such.
        out["pr_auc"] = float(y.mean())
        out["pr_auc_note"] = "constant score; value shown is prevalence (random-ranker PR-AUC)"
    else:
        out["pr_auc"] = float(average_precision_score(y, score))
        out["pr_auc_note"] = ""
    out["brier"] = float(brier_score_loss(y, np.clip(score, 0, 1)))
    scored = df.assign(_score=score)
    rec, prec, n_alerts = topk_recall_precision(scored, "_score")
    out["recall_top20"] = rec
    out["precision_top20"] = prec
    out["n_alerts"] = n_alerts
    out["n_test_rows"] = len(df)
    out["n_positives"] = int(y.sum())
    out["prevalence"] = float(y.mean())
    return out


def main() -> None:
    t0 = time.time()
    md5 = f2.file_md5(DATA)
    reports = f2.load_reports(DATA)
    as_of = reports["week"].max()
    print(f"data: {DATA}")
    print(f"md5: {md5}")
    print(f"reported rows: {len(reports):,}")
    print(f"district-disease pairs: {reports['pair'].nunique():,}")
    print(f"states/UTs: {reports['state_ut'].nunique()}, "
          f"diseases: {sorted(reports['disease'].unique())}")
    print(f"date range: {reports['week'].min().date()} .. {as_of.date()}")
    print(f"as_of (latest available date): {as_of.date()}")

    grid = pd.date_range(reports["week"].min(), as_of, freq="W-MON")
    print(f"building features for {len(grid)} weeks x "
          f"{reports['pair'].nunique()} pairs ...")
    feats = f2.build_features(reports, grid)
    feats = feats[feats["target_known"]].copy()
    print(f"feature rows with known target: {len(feats):,} "
          f"(positives: {int(feats['target'].sum()):,}, "
          f"prevalence: {feats['target'].mean():.4f})")

    all_results: list[dict] = []
    for origin in ORIGINS:
        origin = pd.Timestamp(origin)
        train = feats[feats["forecast_week"] + pd.Timedelta(weeks=2) <= origin]
        test = feats[
            (feats["forecast_week"] >= origin)
            & (feats["forecast_week"] < origin + pd.Timedelta(weeks=52))
        ]
        print(f"\n=== origin {origin.date()} ===")
        print(f"train rows: {len(train):,} (positives {int(train['target'].sum()):,})")
        print(f"test rows: {len(test):,} (positives {int(test['target'].sum())}, "
              f"test weeks: {test['forecast_week'].nunique()})")
        if len(test) == 0 or int(test["target"].sum()) == 0:
            print("  no usable test set — skipping")
            continue

        model = f2.train_model(train)
        scores = {
            f2.MODEL_NAME: f2.predict_proba(model, test),
            **f2.baseline_scores(test),
        }
        for name, score in scores.items():
            r = evaluate(test, score, name)
            r["origin"] = origin.strftime("%Y-%m-%d")
            r["alerts_per_week"] = ALERTS_PER_WEEK
            all_results.append(r)
            print(
                f"  {name:28s} PR-AUC {r['pr_auc']:.4f}  "
                f"Brier {r['brier']:.4f}  "
                f"recall@20 {r['recall_top20']:.3f}  "
                f"precision@20 {r['precision_top20']:.3f}"
            )

    # Pooled (all origins concatenated) — same scoring, recomputed per origin.
    print("\n=== pooled across origins ===")
    pooled: dict[str, list] = {}
    for r in all_results:
        pooled.setdefault(r["model"], []).append(r)
    summary = []
    for name, rs in pooled.items():
        # Prevalence-weighted means of per-origin metrics.
        w = np.array([x["n_test_rows"] for x in rs], dtype=float)
        row = {
            "model": name,
            "pr_auc_pooled": float(np.average([x["pr_auc"] for x in rs], weights=w)),
            "brier_pooled": float(np.average([x["brier"] for x in rs], weights=w)),
            "recall_top20_pooled": float(
                np.average([x["recall_top20"] for x in rs], weights=w)
            ),
            "precision_top20_pooled": float(
                np.average([x["precision_top20"] for x in rs], weights=w)
            ),
            "n_test_rows": int(sum(x["n_test_rows"] for x in rs)),
            "n_positives": int(sum(x["n_positives"] for x in rs)),
            "origins": len(rs),
        }
        summary.append(row)
        print(
            f"  {name:28s} PR-AUC {row['pr_auc_pooled']:.4f}  "
            f"Brier {row['brier_pooled']:.4f}  "
            f"recall@20 {row['recall_top20_pooled']:.3f}  "
            f"precision@20 {row['precision_top20_pooled']:.3f}"
        )

    # Final live forecast from the latest date (for the record).
    print("\n=== live forecast from as_of ===")
    live = f2.predict_next_2_weeks(reports)
    print(live.head(10).to_string(index=False))
    print(f"live forecast rows: {len(live)}, "
          f"mean p: {live['probability'].mean():.4f}, "
          f"max p: {live['probability'].max():.4f}")

    payload = {
        "data_md5": md5,
        "as_of": str(as_of.date()),
        "source": f2.SOURCE_LABEL,
        "horizon_weeks": f2.HORIZON_WEEKS,
        "alerts_per_week": ALERTS_PER_WEEK,
        "n_pairs": int(reports["pair"].nunique()),
        "n_reported_rows": int(len(reports)),
        "per_origin": all_results,
        "pooled": summary,
        "live_top10": live.head(10).to_dict("records"),
        "elapsed_seconds": round(time.time() - t0, 1),
    }
    # JSON-safe: convert timestamps in live_top10.
    for r in payload["live_top10"]:
        for k in ("forecast_date", "as_of_date"):
            r[k] = str(pd.Timestamp(r[k]).date())
    OUT_JSON.write_text(json.dumps(payload, indent=2, default=str))
    print(f"\nwrote {OUT_JSON}")
    print(f"elapsed: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
