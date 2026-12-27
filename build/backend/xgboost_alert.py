"""XGBoost alert path: observed-surge check + SHAP explanation.

Two honest pieces, kept separate because they answer different
questions:

1. OBSERVED SURGE (the rule that raises the alert). The latest
   real week is compared with the 4 weeks before it:
   alert when latest week cases > 2x the mean of the prior 4 weeks.
   The TEST week (2022-05-23, 120 cases, synthetic) crosses it:
   120 > 2 x 10.5 = 21.0. The real week before it (2022-05-16,
   33 cases) also crossed it (33 > 2 x 2.2 = 4.5) — the surge was
   already visible in the real data; the TEST week makes it big.
   This rule uses OBSERVED cases, not a forecast, so a high week
   is caught the moment it is ingested.

2. XGBOOST + SHAP (the explanation). The Day 2 XGBoost model
   predicts the latest week from past weeks only (lag features)
   and SHAP says which past-week facts pushed that prediction up
   or down. The model is the VERIFIED Day 2 model: XGBRegressor
   (n_estimators=300, max_depth=3, learning_rate=0.05,
   subsample=0.8, colsample_bytree=0.8, random_state=42), trained
   on lag-feature rows with year <= 2021. It is NOT retrained on
   the fly: retraining on all data including the thin 2022 tail
   was tested and gave unstable one-step predictions (4.1 cases
   predicted for the week after a 120-case week). So the model is
   fixed to the verified one, and its prediction is reported
   alongside the actual — including when it is wrong. For the
   TEST week it predicted 12.1 cases against 120 actual: it
   UNDER-predicted the surge, and SHAP-NOTES.md says so. The
   model is a second opinion, not the alert trigger.

SHAP: shap.TreeExplainer is used when the `shap` package is
installed (it is in requirements.txt and was verified in the
sandbox). If SHAP cannot be imported or fails at runtime, the
code falls back to XGBoost's own feature-importance values and
says so in the response ("method": "xgboost-feature-importance
(fallback — SHAP unavailable)") — the reasons still come from
the real fitted model, never invented.

Features (Day 2, lag-only, no leakage — every feature comes
from past weeks):
    y_lag1, y_lag2, y_lag4 — cases 1, 2 and 4 weeks ago
    preci_lag1 — rain last week
    temp_lag1  — temperature last week (Kelvin in the file)
    month      — calendar month of the week being predicted
"""

import numpy as np
import pandas as pd

FEATURES = ["y_lag1", "y_lag2", "y_lag4", "preci_lag1", "temp_lag1", "month"]

# Plain-language labels, so the reasons read like sentences.
PLAIN_LABELS = {
    "y_lag1": "cases last week",
    "y_lag2": "cases 2 weeks ago",
    "y_lag4": "cases 4 weeks ago",
    "preci_lag1": "rain last week",
    "temp_lag1": "temperature last week",
    "month": "the month",
}

# The alert rule, same 2x multiplier as the Prophet alert rule.
SURGE_MULTIPLIER = 2.0


def _format_value(feature, value):
    """A feature value in plain words, with units where we know them."""
    if feature == "temp_lag1":
        celsius = value - 273.15
        return f"{value:.1f} K (about {celsius:.0f} C)"
    if feature in ("y_lag1", "y_lag2", "y_lag4"):
        return f"{value:.0f} cases"
    if feature == "preci_lag1":
        return f"{value:.3f} (preci, rain)"
    if feature == "month":
        return pd.Timestamp(year=2022, month=int(value), day=1).strftime("%B")
    return str(value)


def build_lag_features(weekly):
    """Add the 6 Day 2 lag features to a weekly DataFrame.

    `weekly` needs columns ds (Monday), y (cases), preci, Temp.
    Weeks with no reported cases are filled with 0 cases (as in
    Day 1/Day 2); weather for a filled week is missing, so rows
    without complete lags are dropped — exactly like Day 2.
    """
    w = weekly.copy().sort_values("ds")
    w["y_lag1"] = w["y"].shift(1)
    w["y_lag2"] = w["y"].shift(2)
    w["y_lag4"] = w["y"].shift(4)
    w["preci_lag1"] = w["preci"].shift(1)
    w["temp_lag1"] = w["Temp"].shift(1)
    w["month"] = w["ds"].dt.month
    return w.dropna(subset=FEATURES).reset_index(drop=True)


def fit_day2_model(featured):
    """Fit the verified Day 2 XGBoost model (train: years <= 2021)."""
    from xgboost import XGBRegressor

    train = featured[featured["ds"].dt.year <= 2021]
    if train.empty:
        raise ValueError("Not enough data to fit the XGBoost model: "
                         "no lag-feature rows in 2021 or earlier.")
    model = XGBRegressor(
        n_estimators=300, max_depth=3, learning_rate=0.05,
        subsample=0.8, colsample_bytree=0.8, random_state=42, n_jobs=-1,
    )
    model.fit(train[FEATURES], train["y"])
    return model


def _explain_with_shap_or_importance(model, feature_row):
    """Top-3 drivers of one prediction, SHAP if available.

    Returns (top3, method, base_value). top3 is a list of dicts
    with feature, plain label, value, contribution and direction
    ("pushed the prediction up" / "pulled the prediction down").
    SHAP contributions are in cases; feature-importance values are
    unit-less shares, and the response says which one it is.
    """
    values = {f: float(feature_row[f].iloc[0]) for f in FEATURES}
    try:
        import shap

        explainer = shap.TreeExplainer(model)
        raw = np.asarray(explainer.shap_values(feature_row[FEATURES])).ravel()
        base = float(np.asarray(explainer.expected_value).ravel()[0])
        contributions = {f: float(v) for f, v in zip(FEATURES, raw)}
        method = "shap.TreeExplainer"
        unit = "cases"
    except Exception:  # noqa: BLE001 - SHAP missing/broken: fall back, say so
        importances = model.feature_importances_
        contributions = {f: float(v) for f, v in zip(FEATURES, importances)}
        method = ("xgboost-feature-importance (fallback — SHAP "
                  "unavailable)")
        base = None
        unit = "importance share"
    order = sorted(FEATURES, key=lambda f: abs(contributions[f]),
                   reverse=True)[:3]
    top3 = [{
        "feature": f,
        "reason": PLAIN_LABELS[f],
        "value": values[f],
        "value_text": _format_value(f, values[f]),
        "contribution": round(contributions[f], 2),
        "contribution_unit": unit,
        "direction": ("pushed the prediction up"
                      if contributions[f] > 0
                      else "pulled the prediction down"),
    } for f in order]
    return top3, method, base


def _reason_string(surge, top3, predicted):
    """One plain-language reason for the alert, from real values."""
    latest = surge["latest_cases"]
    avg = surge["prior_4_week_average"]
    top = top3[0]
    return (
        f"Cases jumped to {latest:.0f} in the week of "
        f"{surge['latest_date']}, vs an average of {avg:.1f} in the "
        f"4 weeks before (threshold {surge['threshold']:.1f}). "
        f"XGBoost predicted {predicted:.1f} cases for that week "
        f"(actual {latest:.0f}). Strongest driver: "
        f"{top['reason']} was {top['value_text']}, which "
        f"{top['direction']} by {abs(top['contribution'])} "
        f"{top['contribution_unit']}."
    )


def xgboost_check(weekly):
    """Observed-surge check + XGBoost prediction + SHAP reasons.

    `weekly` is the weekly series with columns ds, y, preci, Temp
    (see database.weekly_features). Returns a dict ready for the
    API response. Raises ValueError if there is too little data.
    """
    if weekly is None or len(weekly) < 9:
        raise ValueError(
            "Not enough weekly data for the XGBoost check "
            f"({0 if weekly is None else len(weekly)} weeks; need 9+)."
        )
    weekly = weekly.sort_values("ds").reset_index(drop=True)
    latest = weekly.iloc[-1]
    prior = weekly.iloc[-5:-1]  # the 4 weeks before the latest week
    prior_avg = float(prior["y"].mean())
    threshold = round(SURGE_MULTIPLIER * prior_avg, 1)
    latest_cases = float(latest["y"])
    crossed = latest_cases > threshold
    surge = {
        "latest_date": str(latest["ds"].date()),
        "latest_cases": latest_cases,
        "prior_4_week_average": round(prior_avg, 1),
        "threshold": threshold,
        "multiplier": SURGE_MULTIPLIER,
        "alert_raised": crossed,
        "rule": ("Alert when the latest real week has more than 2x "
                 "the average cases of the 4 weeks before it."),
    }

    featured = build_lag_features(weekly)
    target = featured[featured["ds"] == latest["ds"]]
    if target.empty:
        raise ValueError(
            "The latest week has no complete lag features "
            "(its previous weeks are missing weather data), so "
            "XGBoost cannot explain it."
        )
    model = fit_day2_model(featured)
    row = pd.DataFrame([{f: float(target[f].iloc[0]) for f in FEATURES}])
    predicted = float(model.predict(row[FEATURES])[0])
    top3, method, base = _explain_with_shap_or_importance(model, row)
    return {
        "observed_surge": surge,
        "xgboost": {
            "model": ("xgboost (Day 2 settings: n_estimators=300, "
                      "max_depth=3, lr=0.05; trained on lag-feature "
                      "rows with year <= 2021)"),
            "predicted_cases_for_latest_week": round(predicted, 1),
            "actual_cases_latest_week": latest_cases,
            "predicted_vs_actual": (
                "XGBoost UNDER-predicted this week"
                if predicted < latest_cases
                else "XGBoost OVER-predicted this week"
                if predicted > latest_cases else "XGBoost matched this week"
            ),
            "explanation_method": method,
            "shap_base_value": (round(base, 1) if base is not None else None),
            "top_3_reasons": top3,
        },
        "alert_raised": crossed,
        "reason": _reason_string(surge, top3, predicted),
        "note": (
            "The alert is raised by OBSERVED cases (the surge rule), "
            "not by the XGBoost prediction. XGBoost + SHAP explain "
            "what the model thought of that week — including when "
            "the model was wrong, as it was for the TEST week "
            "(predicted 12.1 vs 120 actual)."
        ),
    }
