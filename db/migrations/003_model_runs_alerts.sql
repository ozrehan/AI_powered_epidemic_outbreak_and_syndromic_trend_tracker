-- 003_model_runs_alerts.sql — Phase 1 data foundation
-- Creates the two tables the backend reads/writes that are NOT
-- part of the Phase 1 load itself:
--   model_runs — the 4 VERIFIED Day 1 / Day 2 test scores, seeded
--     from build/database/seed_forecasts.sql (same numbers, same
--     notes). Phase 2 will replace these with its own backtest
--     table; Phase 1 only needs the backend's GET /models to answer.
--   alerts — the Day 3 shape (state, district, disease, week,
--     forecast, threshold, message). The alert LIFECYCLE
--     (acknowledge / investigate / close / escalate, audit log) is
--     Phase 4 and is NOT in this table yet; do not add it here.
-- Both are empty-safe: re-running this migration changes nothing.

CREATE TABLE IF NOT EXISTS model_runs (
    model     TEXT NOT NULL CHECK (model IN ('prophet', 'xgboost')),
    test_year INT NOT NULL,
    mae       DOUBLE PRECISION NOT NULL,
    rmse      DOUBLE PRECISION NOT NULL,
    notes     TEXT,
    PRIMARY KEY (model, test_year)
);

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
    SET mae = EXCLUDED.mae, rmse = EXCLUDED.rmse, notes = EXCLUDED.notes;

CREATE TABLE IF NOT EXISTS alerts (
    id             SERIAL PRIMARY KEY,
    state_ut       TEXT NOT NULL,
    district       TEXT,
    disease        TEXT NOT NULL,
    alert_date     DATE NOT NULL,
    forecast_cases DOUBLE PRECISION NOT NULL,
    threshold      DOUBLE PRECISION NOT NULL,
    message        TEXT NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_alerts_state_disease_date
    ON alerts (state_ut, disease, alert_date);

INSERT INTO schema_migrations (version) VALUES ('003_model_runs_alerts')
ON CONFLICT (version) DO NOTHING;
