"""Limit 6 — pooled forecast for thin states (states with too little
dengue data for their own Prophet model).

Why this file exists
--------------------
Only 5 states have >= 100 raw dengue reports and can carry their own
forecast: Maharashtra (378), Tamil Nadu (220), Karnataka (190),
Kerala (168), West Bengal (150). Every other state is too thin for a
single-state model, so this module pools ALL states' data into ONE
XGBoost model and lets a thin state borrow strength from the rest.

Model choice — XGBoost, pooled, with state as a feature
--------------------------------------------------------
* XGBoost was chosen because it is the only model we could actually
  run and verify in this sandbox: Prophet is NOT installed here
  (``import prophet`` fails), and the single-state Prophet code in
  ``forecasting.py`` is deliberately left untouched. A pooled Prophet
  with state regressors was considered and rejected: we could not
  install or verify Prophet here, and inventing unverified Prophet
  numbers would be worse than using the XGBoost we can run.
* Features are lag-only (no leakage), the same spirit as Day 2:
  cases 1, 2 and 4 weeks ago, the 4-week rolling mean of lagged
  cases, last week's mean rainfall and temperature, the month, and
  the state itself as a one-hot feature. The state feature is what
  makes it "pooled": the model learns one set of lag patterns and a
  per-state level from the one-hot columns.
* The series are STATE-level weekly series: all districts summed
  per state per week, then re-indexed onto a full Monday grid with
  missing weeks filled with 0 cases (the raw file only has rows for
  weeks with reported cases — exactly as Day 1 did for Maharashtra:
  215 weeks with cases became 662 regular weeks).

Honesty rules built into this module
------------------------------------
* REFUSAL: states with fewer than 20 raw reports get NO forecast.
  ``forecast_thin_state`` raises ``ValueError`` naming the row count
  (e.g. Delhi 18, Gujarat 13, Andhra Pradesh 15). A huge case total
  does not rescue a state — Delhi has 80,452 cases in only 18 rows,
  i.e. a handful of enormous single-week spikes, and that is not a
  series you can forecast from.
* LABEL: every forecast carries
  ``"Limited data — high uncertainty, use with caution"`` and the
  number of raw reports it is based on. A pooled forecast is NEVER
  presented as equally reliable as the Maharashtra single-state
  forecast (Prophet 2021 MAE 14.1). The backtest below shows why:
  the pooled model is much worse on thin states.
* INTERVALS: the 95% interval is prediction +/- 1.96 * sigma, where
  sigma is the standard deviation of that state's own training
  residuals when the state has >= 30 training weeks, otherwise the
  pooled residual sigma across all states. The lower bound is
  clipped at 0 (XGBoost never predicts negative cases). These
  intervals are WIDE on purpose — bursty single-week spikes
  (e.g. Uttar Pradesh 5,768 cases in the week of 2021-08-30,
  Delhi 15,254 in 2015-11-02) make narrow intervals dishonest.
* STALENESS: the forecast starts the week after the state's LAST
  observed week, and that date is returned. Bihar's data ends
  2019-12-16, so a "forecast" for Bihar starts in December 2019 —
  it is stale, and the output says so. Do not present it as a
  forecast for today.

Backtest (run by ``python -m build.backend.pooled_forecast`` or the
``backtest()`` function; exact numbers in docs/THIN-STATE-FORECAST.md)
-----------------------------------------------------------------------
One-step-ahead, same splits as Day 1/Day 2: train pooled up to 2020,
test the whole of 2021 (full 52-week grid, zeros filled); Bihar has
no 2021 data at all, so it is train to 2018 / test 2019 instead.
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd


def _mae(actual, pred):
    return float(np.mean(np.abs(np.asarray(actual) - np.asarray(pred))))


def _rmse(actual, pred):
    return float(np.sqrt(np.mean((np.asarray(actual) - np.asarray(pred)) ** 2)))

try:
    import xgboost as xgb

    XGBOOST_AVAILABLE = True
except ImportError:  # pragma: no cover
    xgb = None  # type: ignore
    XGBOOST_AVAILABLE = False

# ---------------------------------------------------------------- paths
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = PROJECT_ROOT / "data" / "epiclim_clean.csv"

# ---------------------------------------------------------------- rules
MIN_RAW_REPORTS = 20          # refusal rule: fewer raw reports -> no forecast
FORECASTABLE_MIN_REPORTS = 100  # states at/above this have their own model
UNCERTAINTY_LABEL = "Limited data — high uncertainty, use with caution"

# Core XGBoost API (xgb.train / DMatrix), NOT the sklearn wrapper.
# Reason: the sklearn wrapper (XGBRegressor) imports scipy, and the
# scipy version pip installs needs numpy >= 2, while the backend pins
# pandas == 2.1.4 which needs numpy 1.26 — the two cannot coexist in
# one environment. The core API needs only numpy + pandas, so the
# pooled model runs on the exact pinned stack. Same trees, same
# settings as Day 2 (300 rounds, depth 3, eta 0.05).
XGB_PARAMS = dict(
    objective="reg:squarederror", max_depth=3, eta=0.05,
    subsample=0.8, colsample_bytree=0.8, seed=42, nthread=-1,
)
XGB_NUM_ROUNDS = 300

_cache: dict = {}


# ---------------------------------------------------------------- data
def load_state_weekly(disease: str = "Dengue") -> pd.DataFrame:
    """State-level weekly series for one disease.

    All districts summed per state per week, re-indexed onto a full
    Monday grid from the first to the last observed week for that
    state, missing weeks filled with 0 cases. Also keeps the mean
    rainfall / temperature of the reported rows that week (NaN when
    no row was reported that week — filled later with the state mean).

    Returns columns: state, ds (Monday), cases, preci, temp.
    """
    df = pd.read_csv(DATA_PATH, parse_dates=["date"])
    df = df[df["disease"] == disease]
    weekly = (
        df.groupby(["state_ut", "date"])
        .agg(cases=("cases", "sum"),
             preci=("preci", "mean"),
             temp=("Temp", "mean"))
        .reset_index()
        .rename(columns={"state_ut": "state", "date": "ds"})
    )
    out = []
    for state, sub in weekly.groupby("state"):
        full = pd.DataFrame(
            {"ds": pd.date_range(sub["ds"].min(), sub["ds"].max(), freq="W-MON")}
        )
        full["state"] = state
        merged = full.merge(sub, on=["state", "ds"], how="left")
        merged["cases"] = merged["cases"].fillna(0)
        out.append(merged)
    result = pd.concat(out, ignore_index=True).sort_values(["state", "ds"])
    return result.reset_index(drop=True)


def raw_report_count(state: str, disease: str = "Dengue") -> int:
    """Number of raw district-rows for this state+disease in the file."""
    df = pd.read_csv(DATA_PATH, usecols=["state_ut", "disease"])
    return int(((df["state_ut"] == state) & (df["disease"] == disease)).sum())


def _add_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Lag-only features, per state. No leakage: every feature uses
    only weeks strictly before the target week."""
    f = frame.copy()
    f = f.sort_values(["state", "ds"])
    g = f.groupby("state")
    f["lag1"] = g["cases"].shift(1)
    f["lag2"] = g["cases"].shift(2)
    f["lag4"] = g["cases"].shift(4)
    f["roll4"] = g["cases"].shift(1).rolling(4).mean().reset_index(level=0, drop=True)
    f["lag1_preci"] = g["preci"].shift(1)
    f["lag1_temp"] = g["temp"].shift(1)
    f["month"] = f["ds"].dt.month
    f["weekofyear"] = f["ds"].dt.isocalendar().week.astype(int)
    # Weather is missing on zero-filled weeks; fill with the state mean.
    for col in ("preci", "temp", "lag1_preci", "lag1_temp"):
        f[col] = f[col].fillna(f.groupby("state")[col].transform("mean"))
    f["y"] = f["cases"]
    return f


def _feature_columns(frame: pd.DataFrame) -> list[str]:
    base = ["lag1", "lag2", "lag4", "roll4", "lag1_preci", "lag1_temp",
            "month", "weekofyear"]
    states = sorted(frame["state"].unique())
    return base + [f"state_{s}" for s in states]


def _encode(frame: pd.DataFrame, feature_cols: list[str]) -> pd.DataFrame:
    """One-hot the state column against a FIXED column list, so train
    and test / forecast frames always line up."""
    X = frame[["lag1", "lag2", "lag4", "roll4", "lag1_preci", "lag1_temp",
               "month", "weekofyear"]].copy()
    for col in feature_cols:
        if col.startswith("state_"):
            X[col] = (frame["state"] == col[len("state_"):]).astype(int)
    return X[feature_cols]


def _fit_pooled(train_end: pd.Timestamp, disease: str = "Dengue"):
    """Fit the pooled XGBoost on all states' weeks with ds <= train_end.
    Returns (model, feature_cols, residual_sigma_by_state, pooled_sigma,
    train_frame_with_features)."""
    key = ("pooled", str(train_end), disease)
    if key in _cache:
        return _cache[key]
    if not XGBOOST_AVAILABLE:
        raise RuntimeError(
            "XGBoost is not installed, so no pooled forecast can be made. "
            "Install it with: pip install xgboost. "
            "No numbers have been invented."
        )
    weekly = load_state_weekly(disease)
    feat = _add_features(weekly).dropna(subset=["lag1", "lag2", "lag4", "roll4"])
    cols = _feature_columns(feat)
    train = feat[feat["ds"] <= train_end]
    dtrain = xgb.DMatrix(_encode(train, cols), label=train["y"])
    model = xgb.train(XGB_PARAMS, dtrain, num_boost_round=XGB_NUM_ROUNDS)
    resid = train["y"] - model.predict(dtrain)
    train = train.assign(resid=resid)
    sigma_by_state = train.groupby("state")["resid"].std().to_dict()
    pooled_sigma = float(resid.std())
    result = (model, cols, sigma_by_state, pooled_sigma, train)
    _cache[key] = result
    return result


# ---------------------------------------------------------------- backtest
def backtest(state: str, train_end: str, test_start: str, test_end: str,
             disease: str = "Dengue") -> dict:
    """One-step-ahead backtest for one state (same method as Day 2:
    features use ACTUAL past weeks, so this measures the model, not
    the compounding error of a recursive forecast — the recursive
    4-week forecast in forecast_thin_state is weaker than this).

    Returns MAE / RMSE over the full test grid (zeros filled), the
    number of test weeks, and the raw predictions for inspection.
    """
    model, cols, _, _, _ = _fit_pooled(pd.Timestamp(train_end), disease)
    weekly = load_state_weekly(disease)
    feat = _add_features(weekly).dropna(subset=["lag1", "lag2", "lag4", "roll4"])
    test = feat[(feat["state"] == state)
                & (feat["ds"] >= test_start) & (feat["ds"] <= test_end)]
    if test.empty:
        raise ValueError(f"No test weeks for {state} in {test_start}..{test_end}")
    pred = np.maximum(
        model.predict(xgb.DMatrix(_encode(test, cols))), 0
    )
    actual = test["y"].to_numpy(dtype=float)
    return {
        "state": state,
        "disease": disease,
        "train_end": train_end,
        "test_period": f"{test_start}..{test_end}",
        "test_weeks": int(len(test)),
        "test_cases_actual": float(actual.sum()),
        "mae": _mae(actual, pred),
        "rmse": _rmse(actual, pred),
        "actual": [float(x) for x in actual],
        "predicted": [float(x) for x in pred],
        "dates": [str(d.date()) for d in test["ds"]],
    }


# ---------------------------------------------------------------- forecast
def forecast_thin_state(state: str, disease: str = "Dengue", weeks: int = 4) -> dict:
    """Forecast the next `weeks` weeks for a thin state.

    Refuses (ValueError) when the state has fewer than
    MIN_RAW_REPORTS raw reports. States with >= 100 reports already
    have their own single-state model and should use forecasting.py,
    not this pooled fallback — the function still answers for them
    when asked (used here for the Maharashtra control), but the
    label makes clear it is the pooled model, not their own model.
    """
    n_raw = raw_report_count(state, disease)
    if n_raw < MIN_RAW_REPORTS:
        raise ValueError(
            f"No forecast for {disease} in {state}: only {n_raw} raw "
            f"reports in the data (fewer than {MIN_RAW_REPORTS}). "
            f"That is not a series to forecast from — a handful of "
            f"isolated reports, however large, cannot support a "
            f"weekly forecast. Collect more weekly reports first."
        )
    weekly = load_state_weekly(disease)
    state_series = weekly[weekly["state"] == state]
    if state_series.empty:
        raise ValueError(f"No {disease} data at all for {state}.")
    last_week = state_series["ds"].max()
    forecast_start = last_week + pd.Timedelta(weeks=1)

    # Train the pooled model on everything available. Using other
    # states' later weeks is not leakage of THIS state's future —
    # the target state's own future is never used as a feature.
    model, cols, sigma_by_state, pooled_sigma, train = _fit_pooled(
        weekly["ds"].max(), disease
    )
    state_train = train[train["state"] == state]
    sigma = (float(sigma_by_state[state])
             if state in sigma_by_state and len(state_train) >= 30
             else pooled_sigma)
    sigma_source = ("state's own training residuals"
                    if state in sigma_by_state and len(state_train) >= 30
                    else "pooled residual sigma (state too thin for its own)")

    # Recursive forecast: each predicted week becomes the lag for the next.
    history = state_series.set_index("ds")["cases"].copy()
    wx = state_series.set_index("ds")[["preci", "temp"]].copy()
    preci_mean = float(wx["preci"].mean())
    temp_mean = float(wx["temp"].mean())
    rows = []
    future_dates = pd.date_range(forecast_start, periods=weeks, freq="W-MON")
    for ds in future_dates:
        hist = history.sort_index()
        lag1 = float(hist.iloc[-1]) if len(hist) >= 1 else 0.0
        lag2 = float(hist.iloc[-2]) if len(hist) >= 2 else 0.0
        lag4 = float(hist.iloc[-4]) if len(hist) >= 4 else 0.0
        roll4 = float(hist.iloc[-4:].mean()) if len(hist) >= 4 else lag1
        row = pd.DataFrame([{
            "state": state, "ds": ds, "lag1": lag1, "lag2": lag2,
            "lag4": lag4, "roll4": roll4,
            "lag1_preci": preci_mean, "lag1_temp": temp_mean,
            "month": ds.month, "weekofyear": int(ds.isocalendar().week),
        }])
        pred = float(max(
            model.predict(xgb.DMatrix(_encode(row, cols)))[0], 0.0
        ))
        half = 1.96 * sigma
        rows.append({
            "date": str(ds.date()),
            "predicted_cases": round(pred, 1),
            "lower_cases": round(max(pred - half, 0.0), 1),
            "upper_cases": round(pred + half, 1),
        })
        history.loc[ds] = pred
    return {
        "state": state,
        "disease": disease,
        "model": "pooled XGBoost (all states, state as one-hot feature)",
        "raw_reports": n_raw,
        "total_cases_in_data": int(state_series["cases"].sum()),
        "last_observed_week": str(last_week.date()),
        "forecast_start": str(forecast_start.date()),
        "forecast_weeks": weeks,
        "label": UNCERTAINTY_LABEL,
        "interval": "prediction +/- 1.96 x residual sigma "
                    f"(sigma={sigma:.1f}, from {sigma_source}); "
                    "lower bound clipped at 0",
        "forecast": rows,
    }


# ---------------------------------------------------------------- standalone
def _run_backtests() -> None:
    """Backtests printed when the module is run standalone."""
    print("Pooled XGBoost backtest — one-step-ahead, train to 2020, test 2021")
    print("(Bihar: no 2021 data at all, so train to 2018 / test 2019)")
    print()
    cases = [
        ("Telangana", "2020-12-31", "2021-01-04", "2021-12-27"),
        ("Uttar Pradesh", "2020-12-31", "2021-01-04", "2021-12-27"),
        ("Maharashtra", "2020-12-31", "2021-01-04", "2021-12-27"),
        ("Bihar", "2018-12-31", "2019-01-07", "2019-12-30"),
    ]
    for state, te, ts, tn in cases:
        r = backtest(state, te, ts, tn)
        print(f"{state}: {r['test_weeks']} test weeks, "
              f"actual {r['test_cases_actual']:.0f} cases | "
              f"MAE {r['mae']:.1f} | RMSE {r['rmse']:.1f}")
        print(f"   actual:    {[round(x) for x in r['actual']]}")
        print(f"   predicted: {[round(x, 1) for x in r['predicted']]}")
    print()
    print("Secondary check — train to 2021, test 2022 (thin year, few weeks):")
    for state in ("Maharashtra", "Telangana"):
        r = backtest(state, "2021-12-31", "2022-01-03", "2022-06-13")
        print(f"{state} 2022: {r['test_weeks']} test weeks, "
              f"actual {r['test_cases_actual']:.0f} cases | "
              f"MAE {r['mae']:.1f} | RMSE {r['rmse']:.1f}")


def _run_forecasts() -> None:
    print("Forecasts — recursive 4-week pooled forecast")
    print()
    for state in ("Telangana", "Uttar Pradesh", "Bihar",
                  "Delhi", "Gujarat", "Maharashtra"):
        try:
            out = forecast_thin_state(state)
        except ValueError as e:
            print(f"{state}: REFUSED — {e}")
            continue
        print(f"{state}: {out['raw_reports']} raw reports, "
              f"{out['total_cases_in_data']} cases, "
              f"last week {out['last_observed_week']}, "
              f"forecast from {out['forecast_start']}")
        print(f"   label: {out['label']}")
        print(f"   interval: {out['interval']}")
        for row in out["forecast"]:
            print(f"   {row['date']}: {row['predicted_cases']} "
                  f"[{row['lower_cases']} – {row['upper_cases']}]")
    print()


if __name__ == "__main__":
    _run_backtests()
    _run_forecasts()
