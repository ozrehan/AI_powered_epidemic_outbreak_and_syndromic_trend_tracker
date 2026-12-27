-- 004_forecast_results.sql — Stage 2 honest outbreak-probability forecasting
-- Creates the two tables Stage 2 writes:
--   forecast_results — one row per (model, district, disease, forecast
--     date, horizon): the probability of a REPORTED outbreak in the next
--     `horizon_weeks` weeks. "Outbreak" means at least one reported row
--     (cases > 0) for that district-disease in the window. A missing week
--     in the source data means UNKNOWN, never zero.
--   backtest_results — one row per (model, origin_date): the rolling-origin
--     backtest scores (PR-AUC, Brier, recall/precision at a fixed number
--     of alerts per week). See docs/FORECAST-RESULTS.md for the real
--     numbers from the 2018–2022 backtest.
--
-- district_id is TEXT 'state|district': district names repeat across
-- states, so the state is part of the key. state_ut / district are stored
-- alongside for readable queries.
-- as_of_date is the latest date present in the source data the forecast
-- was made from; source names that file. Old data is never shown as
-- current: a forecast is only as fresh as its as_of_date.
-- Both tables are empty-safe: re-running this migration changes nothing.

CREATE TABLE IF NOT EXISTS forecast_results (
    model_name     TEXT NOT NULL,
    district_id    TEXT NOT NULL,
    state_ut       TEXT NOT NULL,
    district       TEXT NOT NULL,
    disease        TEXT NOT NULL,
    forecast_date  DATE NOT NULL,
    horizon_weeks  INT NOT NULL CHECK (horizon_weeks > 0),
    probability    DOUBLE PRECISION NOT NULL CHECK (probability >= 0 AND probability <= 1),
    as_of_date     DATE NOT NULL,
    source         TEXT NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (model_name, district_id, disease, forecast_date, horizon_weeks)
);

CREATE INDEX IF NOT EXISTS idx_forecast_results_date_prob
    ON forecast_results (forecast_date, probability DESC);

CREATE INDEX IF NOT EXISTS idx_forecast_results_district_disease
    ON forecast_results (district_id, disease, forecast_date);

CREATE TABLE IF NOT EXISTS backtest_results (
    model_name      TEXT NOT NULL,
    origin_date     DATE NOT NULL,
    pr_auc          DOUBLE PRECISION,  -- NULL for a constant-score model (e.g. always-zero): PR-AUC is undefined there
    brier           DOUBLE PRECISION NOT NULL,
    recall          DOUBLE PRECISION,  -- recall at alerts_per_week, NULL if no positives in the test window
    precision       DOUBLE PRECISION,  -- precision at alerts_per_week, NULL if no alerts issued
    alerts_per_week INT NOT NULL,
    notes           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (model_name, origin_date)
);

INSERT INTO schema_migrations (version) VALUES ('004_forecast_results')
ON CONFLICT (version) DO NOTHING;
