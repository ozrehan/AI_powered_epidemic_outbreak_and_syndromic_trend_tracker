-- ============================================================
-- Day 3 — Database schema: epidemic tracker
-- PostgreSQL + TimescaleDB
-- Run this once, after the database is up:
--   psql $DATABASE_URL -f schema.sql
-- Plain words: this file only creates empty tables.
-- No data is loaded here. Loading is done by load_data.py.
-- ============================================================

-- TimescaleDB must be installed in the database.
-- (The docker-compose.yml in this folder already uses the
-- TimescaleDB image, so this is ready there.)
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ------------------------------------------------------------
-- Table 1: cases_weekly
-- One row = one district, one week, one disease.
-- This is our cleaned EpiClim file: 8,984 rows.
--
-- IMPORTANT — why there is no UNIQUE key on
-- (date, state, district, disease):
-- the raw file has 1,096 rows that share the same
-- date + state + district + disease. They are separate
-- outbreak reports from the same week (for example,
-- Nashik, dengue, 2009-09-14 appears twice: 57 cases
-- and 39 cases). A unique key would throw away 600 rows.
-- So each row gets its own id number instead, and the
-- weekly total is made by adding rows up (SUM), exactly
-- like Day 1 and Day 2 did in the notebooks.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cases_weekly (
    id         SERIAL PRIMARY KEY,
    date       DATE NOT NULL,          -- Monday of that week
    year       INT NOT NULL,
    week       INT NOT NULL,           -- week number in the year (1-53)
    state_ut   TEXT NOT NULL,          -- e.g. 'Maharashtra'
    district   TEXT NOT NULL,          -- e.g. 'Nashik'
    latitude   DOUBLE PRECISION,
    longitude  DOUBLE PRECISION,
    disease    TEXT NOT NULL,          -- e.g. 'Dengue'
    cases      INT NOT NULL,           -- cases reported that week
    deaths     INT,                    -- often empty (missing in ~72% of rows)
    preci      DOUBLE PRECISION,       -- rain that week
    lai        DOUBLE PRECISION,       -- leaf area index (vegetation)
    temp       DOUBLE PRECISION        -- temperature in Kelvin (307 = about 34 C)
);

-- Make it a TimescaleDB hypertable on the date column.
-- Plain words: TimescaleDB splits the table by time, so
-- asking for "last 52 weeks" stays fast even as years pile up.
SELECT create_hypertable('cases_weekly', 'date', if_not_exists => TRUE);

-- Indexes: these are the questions the app asks most.
-- 1) "Give me dengue in Maharashtra, week by week."
CREATE INDEX IF NOT EXISTS idx_cases_state_disease_date
    ON cases_weekly (state_ut, disease, date);
-- 2) "Give me everything for one district."
CREATE INDEX IF NOT EXISTS idx_cases_district_disease_date
    ON cases_weekly (district, disease, date);

-- ------------------------------------------------------------
-- Table 2: forecasts
-- One row = one model's forecast for one place and one week.
-- Written by the backend (Day 4) after it runs Prophet/XGBoost.
-- district is empty (NULL) when the forecast is for a whole
-- state, which is what Day 1 and Day 2 did for Maharashtra.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS forecasts (
    id              SERIAL PRIMARY KEY,
    model           TEXT NOT NULL CHECK (model IN ('prophet', 'xgboost')),
    state_ut        TEXT NOT NULL,
    district        TEXT,               -- NULL = whole-state forecast
    disease         TEXT NOT NULL,
    forecast_date   DATE NOT NULL,      -- the week being predicted
    predicted_cases DOUBLE PRECISION NOT NULL,
    lower_cases     DOUBLE PRECISION,   -- low end of the forecast range
    upper_cases     DOUBLE PRECISION,   -- high end of the forecast range
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_forecasts_model_disease_date
    ON forecasts (model, disease, forecast_date);

-- ------------------------------------------------------------
-- Table 3: model_runs
-- One row = one model's test score, so a reviewer can see
-- the comparison inside the database itself.
-- Filled by seed_forecasts.sql with the real Day 1 / Day 2
-- numbers. Nothing here is invented.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS model_runs (
    model     TEXT NOT NULL CHECK (model IN ('prophet', 'xgboost')),
    test_year INT NOT NULL,             -- the year we tested on
    mae       DOUBLE PRECISION NOT NULL, -- average error, cases per week
    rmse      DOUBLE PRECISION NOT NULL,
    notes     TEXT,
    PRIMARY KEY (model, test_year)
);

-- ------------------------------------------------------------
-- Table 4: hospitals
-- State-level hospital/service numbers from the HMIS file
-- (hmis-item-rpt-ind-for-2010-11.csv, 16,724 rows).
--
-- HONEST LIMITS — read this before using the table:
-- * The HMIS file has NO district column, so district is
--   always empty here. These are state totals only.
-- * The HMIS file has NO bed counts in it at all. It has
--   service numbers (for example OPD attendance, deliveries).
--   So this table is a baseline of how busy hospitals were,
--   NOT a bed count. "Beds needed" in the app is estimated
--   from forecast cases, never pretended to be measured.
-- * The file is the financial year 2010-11, so April 2010
--   to March 2011. It is old. Say so if asked.
--
-- One row = one state, one parameter, one type, one month.
-- Example row: Maharashtra, "OPD attendance (All)", TOTAL,
-- 2010-04-01, 474441.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS hospitals (
    id         SERIAL PRIMARY KEY,
    state      TEXT NOT NULL,          -- e.g. 'Maharashtra'
    district   TEXT,                   -- always NULL: the file has no districts
    parameter  TEXT NOT NULL,          -- e.g. 'OPD attendance (All)'
    type       TEXT NOT NULL,          -- e.g. 'TOTAL' (HMIS splits some rows by group)
    month_date DATE NOT NULL,          -- first day of the month, e.g. 2010-04-01
    value      DOUBLE PRECISION NOT NULL,
    UNIQUE (state, parameter, type, month_date)
);

CREATE INDEX IF NOT EXISTS idx_hospitals_state_parameter
    ON hospitals (state, parameter, month_date);

-- ------------------------------------------------------------
-- Table 5: alerts
-- One row = one surge alert the system sent.
-- Written by the backend (Day 4) when a forecast crosses
-- its limit. No alert rows are invented here — this table
-- starts empty on purpose.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alerts (
    id             SERIAL PRIMARY KEY,
    state_ut       TEXT NOT NULL,
    district       TEXT,
    disease        TEXT NOT NULL,
    alert_date     DATE NOT NULL,      -- the week the alert is about
    forecast_cases DOUBLE PRECISION NOT NULL,
    threshold      DOUBLE PRECISION NOT NULL, -- the limit that was crossed
    message        TEXT NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_alerts_state_disease_date
    ON alerts (state_ut, disease, alert_date);
