"""Day 4 — the Prophet forecaster, kept separate from the web code.

Honest design, in plain words:

* Prophet is fitted ONCE per state/district/disease and the fitted
  model is kept in memory (cached). Fitting on every API call would
  take minutes each time.
* Training weeks are all the weeks up to the end of 2021 — exactly
  like Day 1. The forecast is for the weeks after that, i.e. 2022.
  For Maharashtra dengue that means the first 4 forecast weeks are
  2022-01-03, 2022-01-10, 2022-01-17 and 2022-01-24, and the numbers
  must match the Day 1 notebook (2022 MAE 5.9, RMSE 8.6).
* Prophet settings are the same as Day 1: yearly seasonality on,
  weekly and daily seasonality off.
* Prophet sometimes predicts NEGATIVE cases in quiet weeks (Day 1
  saw down to -10.6). That is a known Prophet weakness, not a bug
  in this file. The raw number is returned, so it stays checkable
  against Day 1 — a negative forecast means "about zero cases".
* If Prophet is not installed, NO numbers are invented. The caller
  gets prophet_available = False and must answer with a clear
  message plus the stored model scores instead.
"""

import pandas as pd

try:
    from prophet import Prophet

    PROPHET_AVAILABLE = True
except ImportError:
    Prophet = None  # type: ignore
    PROPHET_AVAILABLE = False

# Cache: one fitted model per (state, district, disease).
_cache = {}


def clear_forecast_cache():
    """Forget all fitted Prophet models (used after an ingest)."""
    _cache.clear()


def _train_end(weekly):
    """Last Monday of the last full year before the final year.

    For Maharashtra dengue the data ends 2022-05-16, so training
    ends 2021-12-27 and the forecast starts 2022-01-03 — the same
    split Day 1 used (train 2009-2021, test 2022).
    """
    last_year = int(weekly["ds"].dt.year.max())
    train = weekly[weekly["ds"].dt.year < last_year]
    if train.empty:  # only one year of data: train on all but last 4 weeks
        train = weekly.iloc[:-4]
    return train


def get_forecast(weekly, state, disease, weeks=4, district=None):
    """Fit Prophet (once, cached) and forecast the next `weeks` weeks.

    Returns (forecast_rows, train_description).
    forecast_rows: list of dicts with date, predicted_cases,
    lower_cases, upper_cases.
    Raises RuntimeError if Prophet is not installed.
    """
    if not PROPHET_AVAILABLE:
        raise RuntimeError(
            "Prophet is not installed, so no forecast can be made. "
            "Install it with: pip install prophet "
            "and restart the server. No numbers have been invented."
        )
    if weekly.empty or len(weekly) < 52:
        raise ValueError(
            f"Not enough data to forecast {disease} in {state}: "
            f"only {len(weekly)} weekly rows. Prophet needs at "
            "least a year of weeks."
        )
    key = (state, district or "", disease)
    if key not in _cache:
        train = _train_end(weekly)
        model = Prophet(yearly_seasonality=True,
                        weekly_seasonality=False,
                        daily_seasonality=False)
        model.fit(train)
        _cache[key] = (model, train)
    model, train = _cache[key]

    # Future weeks: only as many as the data has after training ends
    # (20 weeks for Maharashtra dengue in 2022). We then take the
    # first `weeks` of them.
    future = model.make_future_dataframe(
        periods=len(weekly) - len(train), freq="W-MON"
    )
    forecast = model.predict(future)
    after_train = forecast[forecast["ds"] > train["ds"].max()].head(weeks)
    actual = weekly.set_index("ds")["y"]
    rows = []
    for _, r in after_train.iterrows():
        date = pd.Timestamp(r["ds"])
        rows.append({
            "date": date.strftime("%Y-%m-%d"),
            "predicted_cases": round(float(r["yhat"]), 1),
            "lower_cases": round(float(r["yhat_lower"]), 1),
            "upper_cases": round(float(r["yhat_upper"]), 1),
            "actual_cases": (
                float(actual[date]) if date in actual.index else None
            ),
        })
    trained_on = (
        f"{train['ds'].min().date()} to {train['ds'].max().date()} "
        f"({len(train)} weeks)"
    )
    return rows, trained_on
