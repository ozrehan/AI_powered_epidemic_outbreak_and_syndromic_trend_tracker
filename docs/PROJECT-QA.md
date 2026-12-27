# Project Q&A — AI-Powered Epidemic Outbreak & Syndromic Trend Tracker
Updated 24 Dec 2026 — with the real Day 1, Day 2 and Day 3 results. Say each answer in your own words.

## 1. The project in one line
Q: What is your project?
A: An AI system that tracks epidemic outbreaks and symptom trends, forecasts surges, and helps hospitals plan beds and send alerts.

Q: What problem does it solve?
A: Today reporting is manual and late by days or weeks, and nobody predicts a surge, so hospitals run out of beds and staff.

Q: What is new about it?
A: One pipeline for all diseases, plus syndromic early warning, explainable alerts, and bed planning together.

Q: What stage is the system at?
A: A prototype tested on real data in a field-like environment — not a theory, not a finished product.

## 2. Data
Q: Where did the data come from?
A: IDSP government weekly reports, via the EpiClim dataset on Zenodo, record 14580510. I verified it by matching its MD5 checksum.

Q: How big is the dataset?
A: 8,984 rows after cleaning, 791 districts, 36 states, 10 diseases, 7,96,427 cases, 2009–2022.

Q: Why Maharashtra for the first forecast?
A: It has the most dengue data — 378 district-rows, 10,548 cases. Telangana has only 47 rows, too thin to train on.

Q: What are the gaps in the data?
A: Three. 2020 has only 151 rows because COVID disrupted reporting. Deaths are missing in about 72% of rows, so we model cases, not deaths. And bed numbers are estimated, not measured live.

Q: Is the data reliable?
A: Government IDSP reports in a peer-reviewed dataset, and I state its gaps openly instead of hiding them.

## 3. Models — Prophet and XGBoost
Q: Why two models?
A: Prophet catches the season pattern, dengue rising every monsoon. XGBoost catches rain and temperature effects. I tested both and kept Prophet as the main one.

Q: Which model won?
A: Prophet. On 2021, Prophet MAE 14.1, XGBoost 14.6 — almost tied. On 2022, Prophet 5.9, XGBoost 17.4.

Q: What is MAE?
A: Mean absolute error — on average, how many cases per week the forecast was off by. Lower is better.

Q: How did you test the models?
A: Train on 2009–2021, test on 2022. Then a second check: train up to 2020, test the whole of 2021. I quote the 2021 number, because 2022 had only 3 weeks with cases.

Q: Why not ARIMA?
A: Prophet handles seasonality and missing weeks better, and XGBoost can use climate signals ARIMA cannot.

Q: What is SHAP?
A: It shows which factor pushed each alert, so the alert can be trusted and explained. SHAP is in the plan; the XGBoost feature-importance chart is already done.

Q: What mattered most to XGBoost?
A: Last week's cases first, then last week's rain, then last week's temperature.

Q: What if the forecast is wrong?
A: Alerts use thresholds with reasons, and backtesting shows the error before anything goes live. Prophet also predicts minus cases in quiet weeks, down to -10.6 — I say that openly.

## 4. What is built so far (Days 1–3)
Q: What have you built?
A: Day 1, a Prophet forecast notebook for Maharashtra dengue. Day 2, an XGBoost notebook to compare. Day 3, a PostgreSQL + TimescaleDB database with 5 tables. I ran Day 1 and Day 2 myself in Google Colab and the numbers matched exactly.

Q: What is in the database?
A: cases_weekly with 8,984 rows, forecasts, model_runs with the 4 real scores, hospitals with 1,33,464 rows, and alerts, which is empty until the backend writes to it.

Q: What is TimescaleDB, and why use it?
A: It is the time part on top of PostgreSQL, so weekly case data over many years stays fast to search.

Q: What is the backend?
A: FastAPI in Python — Day 4, not built yet. It will give 4 APIs: forecast, district trend, bed capacity, and alerts.

Q: What is the dashboard?
A: React, Day 5, not built yet. One page: trend graph, district heatmap, bed capacity, and surge alerts.

## 5. Nipah
Q: Why Nipah first?
A: Highest fatality at 40–75%, and the latest outbreak is from this month.

Q: How many Nipah cases in India?
A: 11 outbreaks, 2001–2026, 113 cases, 78 deaths, about 69% fatality. Source: Rajya Sabha Question 439, answered 3 February 2026.

Q: What is the latest Nipah news?
A: Telangana, Jagtial and Karimnagar, 7 cases, 5 deaths, last case on 12 December 2026, no new case since then. WHO report 19 December 2026, risk rated low. Source: WHO DON634.

Q: Why can't you forecast Nipah like dengue?
A: Only 113 cases in 25 years cannot train a forecaster. So Nipah is event-based early warning, not forecasting: an AES brain-fever cluster flags it, then a risk map, contact tracing for 21 days, and isolation-bed readiness.

Q: What is syndromic tracking?
A: Watching symptom patterns, like a sudden brain-fever cluster, before lab confirmation arrives.

Q: What is AES?
A: Acute Encephalitis Syndrome — brain fever. A sudden cluster of AES cases can be the first sign of Nipah.

## 6. Beds and alerts
Q: How do you know beds needed?
A: Estimated from forecast cases. I say this openly: it is not measured live.

Q: Does the HMIS file give bed numbers?
A: No, sir. I checked it myself — it has no bed counts and no districts, only state-level service numbers from 2010–11. So beds needed stays an estimate, and a real bed-count source is still missing.

Q: How does an alert work?
A: When the forecast crosses a limit, the system sends an SMS, email and in-app alert, with the SHAP reason for why it fired.

Q: What about real-time data?
A: IDSP data is weekly, so the live part is the dashboard and alerts on the latest week, plus admission logs when a hospital shares them.

## 7. Honest questions
Q: Did you use AI for this?
A: Yes, I used AI tools to draft and organise, verified every number against the sources, and I can explain each decision.

Q: What is the biggest weakness of your project?
A: Two. The 2022 test is thin, only 3 weeks with cases. And bed numbers are estimated, not measured.

Q: What will you do next?
A: Day 4, FastAPI backend. Day 5, React dashboard. Day 6, the Nipah AES early-warning track. Day 7, a full end-to-end test.

## Numbers to remember (write these on your hand, not the slide)
- Maharashtra dengue: 378 rows, 10,548 cases, 662 weeks
- Prophet 2021 MAE 14.1, 2022 MAE 5.9
- XGBoost 2021 MAE 14.6, 2022 MAE 17.4
- Nipah India: 11 outbreaks, 113 cases, 78 deaths, ~69%
- Nipah Telangana now: 7 cases, 5 deaths, last case 12 Dec 2026
- Dengue India 2026: 1,04,004 cases up to October, 33,864 in October alone
- Dataset: 8,984 rows, 791 districts, 7,96,427 cases
