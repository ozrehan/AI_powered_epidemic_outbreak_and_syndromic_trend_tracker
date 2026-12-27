"""Stage 2 — Honest outbreak-probability forecasting (forecast2.py).

Target
------
For each (state, district, disease) pair, the probability that a REPORTED
outbreak occurs in the NEXT 2 WEEKS, where "outbreak" means at least one
reported row (cases > 0) for that district-disease in the next 2 weeks.

Data honesty rules (Stage 2 contract)
--------------------------------------
* The source file (``data/epiclim_clean.csv``) holds REPORTED outbreaks
  only — it is not a complete case count.
* A missing week means UNKNOWN, never zero. Features below therefore
  describe the *reporting record* (was a report filed? how many reports?
  how long since the last report?) and NEVER impute unobserved cases as 0.
  The old Day 1/2 zero-filling mistake is not repeated here.
* Temp / preci / LAI are NOT used as features. Their aggregation is
  unconfirmed and they cannot be combined with live weather. Only lagged
  reporting features plus calendar/season features are used.
* Forecasts start from the latest available date in the file and every
  output carries ``as_of_date`` and ``source``. Old data is never shown
  as current.

Model
-----
sklearn ``HistGradientBoostingClassifier`` (lagged reporting features only).
Baselines compared in the backtest: (a) always "no outbreak", (b) "outbreak
last week", (c) same-season historical rate.

This module has NO database dependency: it is importable and runnable with
only pandas + scikit-learn. Storing results is optional and isolated in
:func:`store_results` (needs a DBAPI connection supplied by the caller).

Contract for the coordinator / backend wiring — see the bottom of this file
and ``docs/FORECAST-RESULTS.md``.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np
import pandas as pd

SOURCE_LABEL = "EpiClim epiclim_clean.csv"
HORIZON_WEEKS = 2
ALERTS_PER_WEEK = 20  # fixed operating point used in the backtest

MODEL_NAME = "hgb_outbreak_prob_v1"
BASELINE_ALWAYS_ZERO = "baseline_always_zero"
BASELINE_LAST_WEEK = "baseline_last_week"
BASELINE_SEASON_RATE = "baseline_season_rate"

# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def file_md5(path: str | Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_reports(path: str | Path) -> pd.DataFrame:
    """Load the cleaned EpiClim file.

    Returns one row per REPORTED outbreak-week with columns:
    ``week`` (Monday, Timestamp), ``state_ut``, ``district``, ``disease``,
    ``cases``, ``deaths``, ``pair`` (``state|district|disease``).
    Rows with cases <= 0 are dropped: they are not a reported outbreak.
    """
    df = pd.read_csv(path)
    df = df.drop(columns=["year", "week"])  # ISO year/week ints, not needed
    df["week"] = pd.to_datetime(df["date"]).dt.normalize()
    df = df.drop(columns=["date"])
    df = df[df["cases"].fillna(0) > 0].copy()
    df["pair"] = (
        df["state_ut"].astype(str)
        + "|"
        + df["district"].astype(str)
        + "|"
        + df["disease"].astype(str)
    )
    return df[
        ["week", "state_ut", "district", "disease", "cases", "deaths", "pair"]
    ].sort_values(["pair", "week"])


# ---------------------------------------------------------------------------
# Feature building — past data only, never future information
# ---------------------------------------------------------------------------

_FEATURE_COLUMNS = [
    "lag_report_1w",
    "lag_report_2w",
    "lag_report_4w",
    "lag_report_8w",
    "lag_report_52w",
    "n_reports_4w",
    "n_reports_8w",
    "n_reports_52w",
    "sum_cases_4w",
    "sum_cases_8w",
    "log_sum_cases_52w",
    "weeks_since_last_report",
    "ever_reported",
    "hist_rate",
    "season_rate",
    "month",
    "iso_week",
    "week_sin",
    "week_cos",
]


def _pair_features(
    b: np.ndarray,
    cases: np.ndarray,
    iso_week: np.ndarray,
    iso_year: np.ndarray,
) -> dict[str, np.ndarray]:
    """All features for one pair over the full Monday grid (vectorized).

    ``b``: 1 if a report was filed that week, else 0 (no report filed —
    a fact about the reporting record, never an imputed case count).
    ``cases``: reported cases that week (0 when no report filed).
    """
    T = len(b)
    idx = np.arange(T)

    def lag(k: int) -> np.ndarray:
        out = np.zeros(T, dtype=float)
        out[k:] = b[:-k]
        return out

    def roll_sum(x: np.ndarray, n: int) -> np.ndarray:
        cs = np.concatenate([[0.0], np.cumsum(x)])
        # sum over weeks (i-n, i] — the past n weeks excluding week i itself
        out = cs[idx] - cs[np.maximum(idx - n, 0)]
        return out

    # Weeks since last report (capped at 156; 156 if never reported).
    last_idx = np.where(b > 0, idx, -1)
    last_idx = np.maximum.accumulate(last_idx)
    weeks_since = np.where(
        last_idx >= 0, np.minimum(idx - last_idx, 156), 156
    ).astype(float)

    # Historical rate: reports so far / weeks since first report.
    cum_b = np.cumsum(b)
    first_idx = int(np.argmax(b)) if b.any() else T
    denom = np.maximum(idx - first_idx + 1, 1)
    hist_rate = np.where(idx >= first_idx, cum_b / denom, 0.0)

    # Same-season historical rate: same ISO week number in prior years.
    # Sort by (iso_week, iso_year); within each iso-week group, expanding
    # mean of b shifted by one year (past years only).
    order = np.lexsort((iso_year, iso_week))
    b_sorted = b[order]
    season_rate_sorted = np.zeros(T, dtype=float)
    # group boundaries in sorted order
    _, starts = np.unique(iso_week[order], return_index=True)
    bounds = np.append(starts, T)
    for s, e in zip(bounds[:-1], bounds[1:]):
        grp = b_sorted[s:e]
        cs = np.concatenate([[0.0], np.cumsum(grp)])
        cnt = np.arange(e - s, dtype=float)
        season_rate_sorted[s:e] = np.where(
            cnt > 0, cs[:-1] / np.maximum(cnt, 1), 0.0
        )
    season_rate = np.empty(T, dtype=float)
    season_rate[order] = season_rate_sorted

    r4 = roll_sum(b, 4)
    r8 = roll_sum(b, 8)
    r52 = roll_sum(b, 52)
    return {
        "lag_report_1w": lag(1),
        "lag_report_2w": lag(2),
        "lag_report_4w": lag(4),
        "lag_report_8w": lag(8),
        "lag_report_52w": lag(52),
        "n_reports_4w": r4,
        "n_reports_8w": r8,
        "n_reports_52w": r52,
        "sum_cases_4w": roll_sum(cases, 4),
        "sum_cases_8w": roll_sum(cases, 8),
        "log_sum_cases_52w": np.log1p(roll_sum(cases, 52)),
        "weeks_since_last_report": weeks_since,
        "ever_reported": (cum_b > 0).astype(float),
        "hist_rate": hist_rate,
        "season_rate": season_rate,
    }


def build_features(
    reports: pd.DataFrame,
    forecast_weeks: pd.DatetimeIndex | list,
    horizon_weeks: int = HORIZON_WEEKS,
) -> pd.DataFrame:
    """Build one feature row per (district-disease pair, forecast week).

    Parameters
    ----------
    reports:
        Output of :func:`load_reports` — reported outbreak-weeks only.
    forecast_weeks:
        Mondays for which a forecast is made. Features use reports with
        ``week <= forecast_week`` only; the target is whether a report
        exists in ``(forecast_week, forecast_week + horizon_weeks]``.
    horizon_weeks:
        Forecast horizon (2 by contract).

    Returns
    -------
    DataFrame with ``pair``, ``state_ut``, ``district``, ``disease``,
    ``forecast_week``, ``target`` (1/0/NaN — NaN when the target window
    runs past the last available date, i.e. the target is unknowable),
    ``target_known`` (bool), plus the feature columns in
    ``_FEATURE_COLUMNS``.

    Honesty note: a week with no report contributes "no report filed"
    (0 reports, 0 reported cases in the window) — a fact about the
    reporting record. It is NOT treated as "0 cases occurred".
    ``weeks_since_last_report`` is capped at 156 and is 156 when a pair
    has never reported.
    """
    reports = reports.sort_values(["pair", "week"])
    forecast_weeks = pd.DatetimeIndex(forecast_weeks)
    first_monday = reports["week"].min()
    last_monday = reports["week"].max()
    grid = pd.date_range(first_monday, last_monday, freq="W-MON")
    T = len(grid)
    grid_pos = {d: i for i, d in enumerate(grid)}
    iso = grid.isocalendar()
    iso_week = iso["week"].to_numpy(dtype=int)
    iso_year = iso["year"].to_numpy(dtype=int)
    month = grid.month.to_numpy(dtype=int)
    week_sin = np.sin(2 * np.pi * iso_week / 52.0)
    week_cos = np.cos(2 * np.pi * iso_week / 52.0)

    fw_pos = np.array([grid_pos[d] for d in forecast_weeks], dtype=int)
    # Target: any report in the next `horizon_weeks` weeks.
    # target_known is False when the window runs past the grid end.
    frames: list[pd.DataFrame] = []
    pair_meta = reports.drop_duplicates("pair")[
        ["pair", "state_ut", "district", "disease"]
    ]
    for pair, g in reports.groupby("pair"):
        b = np.zeros(T, dtype=float)
        cases = np.zeros(T, dtype=float)
        for w, c in zip(g["week"], g["cases"]):
            i = grid_pos.get(w)
            if i is not None:
                b[i] = 1.0
                cases[i] = float(c)
        feats = _pair_features(b, cases, iso_week, iso_year)
        # Target over the requested forecast weeks.
        tgt = np.full(len(fw_pos), np.nan)
        known = np.zeros(len(fw_pos), dtype=bool)
        for j, p in enumerate(fw_pos):
            end = p + horizon_weeks
            if end < T:
                known[j] = True
                tgt[j] = 1.0 if b[p + 1 : end + 1].any() else 0.0
        frames.append(
            pd.DataFrame(
                {
                    "pair": pair,
                    "forecast_week": forecast_weeks,
                    "target": tgt,
                    "target_known": known,
                    "month": month[fw_pos],
                    "iso_week": iso_week[fw_pos],
                    "week_sin": week_sin[fw_pos],
                    "week_cos": week_cos[fw_pos],
                    **{k: v[fw_pos] for k, v in feats.items()},
                }
            )
        )
    out = pd.concat(frames, ignore_index=True)
    out = out.merge(pair_meta, on="pair", how="left")
    cols = [
        "pair",
        "state_ut",
        "district",
        "disease",
        "forecast_week",
        "target",
        "target_known",
    ] + _FEATURE_COLUMNS
    return out[cols]


# ---------------------------------------------------------------------------
# Training / prediction
# ---------------------------------------------------------------------------


def train_model(train: pd.DataFrame, model_name: str = MODEL_NAME):
    """Train the gradient-boosting probability model.

    ``train`` is a feature frame from :func:`build_features` restricted to
    rows with a known target. Returns the fitted classifier. Uses
    ``HistGradientBoostingClassifier`` (scikit-learn); XGBoost is NOT
    required. The fitted model's class is recorded by the caller.
    """
    from sklearn.ensemble import HistGradientBoostingClassifier

    X = train[_FEATURE_COLUMNS]
    y = train["target"].astype(int)
    clf = HistGradientBoostingClassifier(
        max_iter=300,
        learning_rate=0.06,
        max_leaf_nodes=31,
        min_samples_leaf=40,
        l2_regularization=1.0,
        random_state=42,
    )
    clf.fit(X, y)
    return clf


def predict_proba(model, features: pd.DataFrame) -> np.ndarray:
    """Outbreak probability in the next ``HORIZON_WEEKS`` weeks, per row."""
    return model.predict_proba(features[_FEATURE_COLUMNS])[:, 1]


def _explain_row(row) -> list:
    """Plain-language reasons for one forecast, from the model's own
    lagged reporting features (see build_features). These are the
    model's inputs in words — NOT SHAP values. Every line is a fact
    about the reporting record for this district-disease pair.
    """
    reasons = []
    reasons.append(
        "Reported last week" if row["lag_report_1w"] > 0
        else "No report last week")
    reasons.append(
        f"{int(row['n_reports_4w'])} report(s) in the last 4 weeks, "
        f"{int(row['sum_cases_4w'])} cases; "
        f"{int(row['n_reports_8w'])} in the last 8 weeks.")
    weeks_since = int(row["weeks_since_last_report"])
    reasons.append(
        f"Weeks since the last report: {weeks_since}."
        if weeks_since < 156 else "Never reported before.")
    reasons.append(
        f"Same-season rate: {float(row['season_rate']):.0%} of past "
        "years had a report in this calendar week.")
    reasons.append(
        "Model hgb_outbreak_prob_v1, pooled PR-AUC 0.048 — low skill: "
        "investigate, do not treat as confirmed.")
    return reasons


def predict_next_2_weeks(
    reports: pd.DataFrame,
    model=None,
    train: pd.DataFrame | None = None,
    as_of: pd.Timestamp | None = None,
    source: str = SOURCE_LABEL,
) -> pd.DataFrame:
    """Forecast the next 2 weeks from the latest available date.

    Trains ``model`` on ``train`` (defaults: all knowable-target rows) if
    no fitted model is supplied, then predicts for the forecast week equal
    to the latest report date. Returns one row per pair with
    ``forecast_date`` (the Monday the forecast is made from),
    ``horizon_weeks``, ``probability``, ``as_of_date`` and ``source`` —
    the exact columns the ``forecast_results`` table stores.
    """
    if as_of is None:
        as_of = reports["week"].max()
    if model is None:
        if train is None:
            all_weeks = pd.date_range(
                reports["week"].min(), as_of, freq="W-MON"
            )
            train = build_features(reports, all_weeks)
            train = train[train["target_known"]]
        model = train_model(train)
    feats = build_features(reports, pd.DatetimeIndex([as_of]))
    feats["probability"] = predict_proba(model, feats)
    feats["reasons"] = feats.apply(_explain_row, axis=1)
    out = feats[
        ["pair", "state_ut", "district", "disease", "probability", "reasons"]
    ].copy()
    out["forecast_date"] = as_of
    out["horizon_weeks"] = HORIZON_WEEKS
    out["as_of_date"] = as_of
    out["source"] = source
    return out.sort_values("probability", ascending=False)


# ---------------------------------------------------------------------------
# Baselines (used by the backtest; also importable by the backend)
# ---------------------------------------------------------------------------


def baseline_scores(features: pd.DataFrame) -> dict[str, np.ndarray]:
    """Scores for the three baselines, aligned with ``features`` rows.

    * ``baseline_always_zero`` — constant 0 (predicts no outbreak).
    * ``baseline_last_week`` — 1 if a report was filed last week else 0.
    * ``baseline_season_rate`` — same-season historical rate.
    """
    n = len(features)
    return {
        BASELINE_ALWAYS_ZERO: np.zeros(n),
        BASELINE_LAST_WEEK: features["lag_report_1w"].to_numpy(dtype=float),
        BASELINE_SEASON_RATE: features["season_rate"].to_numpy(dtype=float),
    }


# ---------------------------------------------------------------------------
# Precomputed forecast — the Render free-tier fix (27 Dec 2026)
# ---------------------------------------------------------------------------
# Measured 27 Dec 2026 (sandbox, same data): the full training path in
# predict_next_2_weeks() peaks at 1,031 MB RSS — build_features alone
# builds a 1,262,588-row frame (687 MB) and the 300-iteration HGB fit
# takes it to 1,031 MB in 85 s. Render's free tier allows 512 MB, so
# every /api/v2/risk-map and /forecast2 call was OOM-killed (502) and
# the frontend showed the map grey. The training itself is NOT the
# problem — it is a one-off, deterministic computation on static data
# (newest case data 2022-06-13). So it is done OFFLINE, once, by
# scripts/precompute_forecast.py, and the exact probabilities +
# reasons are shipped as a small JSON file. The backend serves that
# file in milliseconds and NEVER trains on a request. If the data
# ever changes (a newer as_of date), the backend serves the
# precomputed map labelled stale instead of crashing — see main.py
# _ensure_forecast_cache — and a maintainer re-runs the script and
# commits the new JSON. The probabilities in the file are the exact
# output of predict_next_2_weeks() (model hgb_outbreak_prob_v1);
# nothing in them is a rule, an estimate, or a re-trained light
# model. (A light re-training was measured too — every-4th-week
# origins, 150 iterations: 397 MB peak — but its probabilities
# differ sharply from the full model, max 0.33 vs 0.19, so it is NOT
# shipped as the product forecast.)
# ---------------------------------------------------------------------------

import json as _json

PRECOMPUTED_PATH = Path(__file__).resolve().parent / "data" / "forecast_hgb_v1.json"

_FORECAST_COLUMNS = [
    "pair", "state_ut", "district", "disease", "probability", "reasons",
    "forecast_date", "horizon_weeks", "as_of_date", "source",
]


def save_precomputed_forecast(forecasts: pd.DataFrame, path: str | Path,
                              data_md5: str) -> dict:
    """Write the exact output of predict_next_2_weeks() as JSON.

    Returns the metadata dict stored alongside the rows.
    """
    rows = []
    for r in forecasts.itertuples():
        rows.append({
            "pair": str(r.pair), "state_ut": str(r.state_ut),
            "district": str(r.district), "disease": str(r.disease),
            "probability": round(float(r.probability), 4),
            "reasons": [str(x) for x in r.reasons],
            "forecast_date": str(r.forecast_date)[:10],
            "horizon_weeks": int(r.horizon_weeks),
            "as_of_date": str(r.as_of_date)[:10],
            "source": str(r.source),
        })
    meta = {
        "model": MODEL_NAME,
        "as_of_date": str(forecasts["as_of_date"].iloc[0])[:10],
        "data_md5": data_md5,
        "n_pairs": len(rows),
        "n_reported_rows": None,  # filled in by the caller when known
        "generated_by": "scripts/precompute_forecast.py (full v1 training)",
        "note": ("Exact output of forecast2.predict_next_2_weeks(). "
                 "Pooled backtest PR-AUC 0.048, precision@20 0.087 — "
                 "low skill: investigate, do not treat as confirmed. "
                 "See docs/FORECAST-RESULTS.md."),
    }
    payload = {"meta": meta, "forecasts": rows}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_json.dumps(payload), encoding="utf-8")
    return meta


def load_precomputed_forecast(path: str | Path | None = None):
    """Load the precomputed forecast file.

    Returns ``(forecasts_df, meta)`` with the same columns
    predict_next_2_weeks() returns, or ``(None, None)`` when the
    file is missing or unreadable. Never raises, never trains.
    """
    try:
        p = Path(path) if path is not None else PRECOMPUTED_PATH
        payload = _json.loads(p.read_text(encoding="utf-8"))
        rows = payload["forecasts"]
        df = pd.DataFrame(rows, columns=_FORECAST_COLUMNS)
        df["probability"] = df["probability"].astype(float)
        df["horizon_weeks"] = df["horizon_weeks"].astype(int)
        return df, dict(payload["meta"])
    except Exception:  # noqa: BLE001 - a missing/bad file is "not available"
        return None, None


# ---------------------------------------------------------------------------
# Optional persistence — needs a caller-supplied DBAPI connection.
# No import of any DB driver happens at module import time.
# ---------------------------------------------------------------------------

INSERT_FORECAST = """
INSERT INTO forecast_results
    (model_name, district_id, state_ut, district, disease,
     forecast_date, horizon_weeks, probability, as_of_date, source)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (model_name, district_id, disease, forecast_date, horizon_weeks)
DO UPDATE SET probability = EXCLUDED.probability,
                as_of_date = EXCLUDED.as_of_date,
                source = EXCLUDED.source;
"""

INSERT_BACKTEST = """
INSERT INTO backtest_results
    (model_name, origin_date, pr_auc, brier, recall, precision,
     alerts_per_week, notes)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (model_name, origin_date) DO UPDATE
    SET pr_auc = EXCLUDED.pr_auc, brier = EXCLUDED.brier,
        recall = EXCLUDED.recall, precision = EXCLUDED.precision,
        alerts_per_week = EXCLUDED.alerts_per_week,
        notes = EXCLUDED.notes;
"""


def district_id(state_ut: str, district: str) -> str:
    """Stable district key: ``state|district`` (district names repeat
    across states, so the state is part of the key)."""
    return f"{state_ut}|{district}"


def store_results(conn, forecasts: pd.DataFrame, backtest: pd.DataFrame | None = None) -> None:
    """Write forecast / backtest rows via a caller-supplied DBAPI connection
    (e.g. a psycopg connection from the backend). Creates nothing; run
    migration ``004_forecast_results.sql`` first. Commits on success.
    """
    cur = conn.cursor()
    for _, r in forecasts.iterrows():
        cur.execute(
            INSERT_FORECAST,
            (
                MODEL_NAME,
                district_id(str(r["state_ut"]), str(r["district"])),
                str(r["state_ut"]),
                str(r["district"]),
                str(r["disease"]),
                pd.Timestamp(r["forecast_date"]).date(),
                int(r["horizon_weeks"]),
                float(r["probability"]),
                pd.Timestamp(r["as_of_date"]).date(),
                str(r["source"]),
            ),
        )
    if backtest is not None:
        for _, r in backtest.iterrows():
            cur.execute(
                INSERT_BACKTEST,
                (
                    str(r["model_name"]),
                    pd.Timestamp(r["origin_date"]).date(),
                    None if pd.isna(r["pr_auc"]) else float(r["pr_auc"]),
                    float(r["brier"]),
                    None if pd.isna(r["recall"]) else float(r["recall"]),
                    None if pd.isna(r["precision"]) else float(r["precision"]),
                    int(r["alerts_per_week"]),
                    None if pd.isna(r.get("notes")) else str(r["notes"]),
                ),
            )
    conn.commit()


# ---------------------------------------------------------------------------
# Coordinator / backend wiring contract
# ---------------------------------------------------------------------------
# Endpoint (suggested):  GET /forecast2?state=<state>&top=<n>
#   - Loads data/epiclim_clean.csv (or the DB's cases table once the live
#     feed exists), calls load_reports() -> predict_next_2_weeks(),
#     returns the top-n pairs by probability.
#   - Response row: {district_id, state_ut, district, disease,
#     forecast_date, horizon_weeks, probability, as_of_date, source}.
#   - The backend must NOT cache or re-serve old forecasts: as_of_date is
#     the latest date in the source file; if the file is stale, the
#     response still says so via as_of_date.
# Functions to call (in order):
#   1. reports = forecast2.load_reports("data/epiclim_clean.csv")
#   2. forecasts = forecast2.predict_next_2_weeks(reports)
#      (trains on all knowable data; ~1-2 min on this file)
#   3. Optionally: forecast2.store_results(conn, forecasts, backtest_df)
#      after running db/migrations/004_forecast_results.sql.
# Backtest entry point: python build/notebooks/stage2_outbreak_probability.py
#   — it replays the rolling-origin backtest and writes
#   build/notebooks/stage2_results.json plus docs/FORECAST-RESULTS.md.
