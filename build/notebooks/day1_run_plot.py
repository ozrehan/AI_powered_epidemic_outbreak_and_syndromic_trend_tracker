"""Re-run of the Day 1 notebook logic (cells 4-13), only to save the forecast
plot as a PNG. The original notebook file is NOT edited; this script mirrors
its cells exactly (same data, same Prophet settings) and re-prints the same
metrics so they can be cross-checked against the executed notebook.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from prophet import Prophet
from sklearn.metrics import mean_absolute_error, mean_squared_error

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "..", "data", "epiclim_clean.csv")
OUT = os.path.join(HERE, "day1_forecast_plot.png")

df = pd.read_csv(DATA, parse_dates=["date"])
maha = df[(df["state_ut"] == "Maharashtra") & (df["disease"] == "Dengue")]
print("District-rows:", len(maha), "| Total cases:", int(maha["cases"].sum()))

weekly = maha.groupby("date")["cases"].sum().reset_index()
weekly.columns = ["ds", "y"]
full_weeks = pd.date_range(weekly["ds"].min(), weekly["ds"].max(), freq="W-MON")
weekly = weekly.set_index("ds").reindex(full_weeks, fill_value=0).reset_index()
weekly.columns = ["ds", "y"]
print("Weekly rows:", len(weekly), "| Total cases:", int(weekly["y"].sum()))

train = weekly[weekly["ds"].dt.year <= 2021]
test = weekly[weekly["ds"].dt.year == 2022]
print("Train weeks:", len(train), "| Test weeks:", len(test))

model = Prophet(yearly_seasonality=True, weekly_seasonality=False, daily_seasonality=False)
model.fit(train)
future = model.make_future_dataframe(periods=len(test), freq="W-MON")
forecast = model.predict(future)

pred_2022 = forecast[forecast["ds"].isin(test["ds"])]["yhat"].values
actual_2022 = test["y"].values
print("2022 MAE:", round(mean_absolute_error(actual_2022, pred_2022), 1))
print("2022 RMSE:", round(np.sqrt(mean_squared_error(actual_2022, pred_2022)), 1))

fig, ax = plt.subplots(figsize=(10, 4))
ax.plot(train["ds"], train["y"], label="Train (2009–2021)")
ax.plot(test["ds"], test["y"], "o-", label="Actual 2022")
ax.plot(test["ds"], pred_2022, "s--", label="Forecast 2022")
ax.set_title("Dengue in Maharashtra — Prophet forecast vs actual")
ax.set_ylabel("Cases per week")
ax.legend()
fig.tight_layout()
fig.savefig(OUT, dpi=150)
print("Saved:", OUT)
