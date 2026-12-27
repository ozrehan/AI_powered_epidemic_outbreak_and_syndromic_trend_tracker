-- ============================================================
-- Day 3 — Seed the model comparison table (model_runs)
-- Run after schema.sql:
--   psql $DATABASE_URL -f seed_forecasts.sql
--
-- These are the REAL numbers from Day 1 and Day 2, tested in
-- Google Colab on Maharashtra dengue. Nothing is invented.
-- 2021 is the number to quote: it is a full 52-week test.
-- 2022 is thin: only 3 weeks had reported cases (53 total).
-- Prophet is the main forecaster; XGBoost is a second opinion.
-- Safe to re-run: ON CONFLICT just updates the same 4 rows.
-- ============================================================

INSERT INTO model_runs (model, test_year, mae, rmse, notes) VALUES
    ('prophet', 2021, 14.1, 20.4,
     'Day 1. Full 52-week test. Main forecaster.'),
    ('prophet', 2022, 5.9, 8.6,
     'Day 1. Only 20 weeks (data ends 2022-05-16), 3 weeks with cases. Thin test.'),
    ('xgboost', 2021, 14.6, 21.4,
     'Day 2. Lag-only features: last week cases, rain, temperature, month.'),
    ('xgboost', 2022, 17.4, 22.5,
     'Day 2. Worse than Prophet on 2022: it guessed 22-55 cases in quiet weeks when the real number was 0.')
ON CONFLICT (model, test_year) DO UPDATE
    SET mae   = EXCLUDED.mae,
        rmse  = EXCLUDED.rmse,
        notes = EXCLUDED.notes;
