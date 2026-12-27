-- 005_live_data.sql — Stage 3 (Live data), 25 Dec 2026
--
-- Live-data tables. NOTHING here touches the EpiClim series
-- (disease_reports, 001_init.sql) — IDSP outbreak events and clinic
-- reports are separate streams and must never be mixed into the
-- forecast input. See docs/IDSP-BACKFILL.md and docs/CLINIC-REPORTS.md.
--
--   idsp_imports      one row per weekly NCDC/IDSP PDF fetched
--   idsp_rows         one row per parsed outbreak event (+ bad parses,
--                     kept in the review queue, never dropped)
--   idsp_fetch_checks one row per daily check by scripts/fetch_idsp.py
--   facilities        clinics / health facilities that file reports
--   clinic_reports    syndromic reports filed by facilities, with
--                     exactly-once sync (client_uuid UNIQUE)
--
-- Re-running this migration changes nothing (all IF NOT EXISTS).

-- -----------------------------------------------------------------
-- IDSP weekly outbreak PDFs
-- -----------------------------------------------------------------
CREATE TABLE IF NOT EXISTS idsp_imports (
    id             SERIAL PRIMARY KEY,
    source_url     TEXT NOT NULL UNIQUE,   -- exact PDF URL (incl. numeric suffix)
    week_start     DATE,                   -- Monday of the report week
    report_year    INT,
    report_week    INT,
    fetched_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    rows_imported  INT NOT NULL DEFAULT 0,
    rows_review    INT NOT NULL DEFAULT 0,
    status         TEXT NOT NULL DEFAULT 'ok'
                   CHECK (status IN ('ok', 'partial', 'failed')),
    notes          TEXT
);

CREATE TABLE IF NOT EXISTS idsp_rows (
    id             BIGSERIAL PRIMARY KEY,
    import_id      INT REFERENCES idsp_imports (id),
    unique_id      TEXT,                   -- e.g. AS/KOK/2026/36/1448 (NULL when unparseable)
    state_ut       TEXT,
    district       TEXT,
    disease        TEXT,
    cases          INT CHECK (cases IS NULL OR cases >= 0),
    deaths         INT CHECK (deaths IS NULL OR deaths >= 0),
    outbreak_start DATE,
    reported_date  DATE,
    week_start     DATE,
    report_year    INT,
    report_week    INT,
    source_url     TEXT NOT NULL,          -- PDF URL the row came from
    source_page    INT,                    -- page number inside the PDF
    status         TEXT,                   -- 'Under Surveillance' | 'Under Control'
    row_hash       TEXT NOT NULL,          -- sha256 of canonical row content
    review_status  TEXT NOT NULL DEFAULT 'ok'
                   CHECK (review_status IN ('ok', 'review')),
    review_reason  TEXT,                   -- why this row needs a human (NULL when ok)
    raw_text       TEXT,                   -- verbatim extracted text of the row
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_url, row_hash)          -- dedupe: never import the same row twice
);

CREATE INDEX IF NOT EXISTS idx_idsp_rows_week
    ON idsp_rows (report_year, report_week);
CREATE INDEX IF NOT EXISTS idx_idsp_rows_state_disease
    ON idsp_rows (state_ut, disease);
CREATE INDEX IF NOT EXISTS idx_idsp_rows_review
    ON idsp_rows (review_status) WHERE review_status = 'review';

-- One row per daily check, even when nothing new was published.
-- "Last check" = MAX(checked_at). A failed check (e.g. NCDC 403)
-- is recorded as status='failed', never silently skipped.
CREATE TABLE IF NOT EXISTS idsp_fetch_checks (
    id            SERIAL PRIMARY KEY,
    checked_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    listing_url   TEXT NOT NULL DEFAULT 'https://ncdc.mohfw.gov.in/includes/WeeklyOutbreaks.php',
    weeks_listed  INT,                    -- weeks found on the listing page
    new_weeks     INT NOT NULL DEFAULT 0, -- weeks imported by this check
    status        TEXT NOT NULL DEFAULT 'ok'
                  CHECK (status IN ('ok', 'failed', 'partial')),
    error         TEXT,                   -- exact error when status != 'ok'
    notes         TEXT
);

-- -----------------------------------------------------------------
-- Facilities + clinic (syndromic) reports
-- -----------------------------------------------------------------
-- Facilities are registered by a health authority, not by the
-- clinic app itself. district_id references districts (001_init)
-- when the district is known; NULL means "not yet mapped" — never
-- guessed. A facility with no district can still file reports.
CREATE TABLE IF NOT EXISTS facilities (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,            -- e.g. 'PHC Narayanpur'
    facility_type TEXT,                   -- PHC | CHC | District Hospital | Private | Other
    district_id INT REFERENCES districts (id),
    state_ut    TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Clinic reports are a SEPARATE stream from IDSP/epiclim data.
-- They are syndromic counts filed by a facility (including zero
-- reports), NOT confirmed outbreak events, and must never be
-- written into disease_reports or fed to the forecast.
CREATE TABLE IF NOT EXISTS clinic_reports (
    id              BIGSERIAL PRIMARY KEY,
    facility_id     INT NOT NULL REFERENCES facilities (id),
    reported_by     TEXT,                 -- name / staff id of the person filing
    report_date     DATE NOT NULL,        -- the day the cases were seen
    disease         TEXT NOT NULL,        -- disease / syndrome label, e.g. 'Dengue'
    cases           INT NOT NULL CHECK (cases >= 0),
    deaths          INT NOT NULL DEFAULT 0 CHECK (deaths >= 0),
    is_zero_report  BOOLEAN NOT NULL DEFAULT FALSE,  -- TRUE when cases = 0 (no cases seen)
    is_test         BOOLEAN NOT NULL DEFAULT FALSE,  -- test/synthetic rows, excluded from live views
    source          TEXT NOT NULL DEFAULT 'clinic'
                    CHECK (source = 'clinic'),
    duplicate_flag  TEXT NOT NULL DEFAULT 'none'
                    CHECK (duplicate_flag IN ('none', 'same-key', 'same-uuid')),
    implausible_flag BOOLEAN NOT NULL DEFAULT FALSE, -- >10x recent median or >1000 cases
    implausible_reason TEXT,
    review_status   TEXT NOT NULL DEFAULT 'ok'
                    CHECK (review_status IN ('ok', 'review')),
    review_reason   TEXT,
    client_uuid     UUID NOT NULL UNIQUE, -- exactly-once sync key from the clinic app
    synced_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (deaths <= cases)
);

CREATE INDEX IF NOT EXISTS idx_clinic_reports_facility_date
    ON clinic_reports (facility_id, report_date);
CREATE INDEX IF NOT EXISTS idx_clinic_reports_disease_date
    ON clinic_reports (disease, report_date);
CREATE INDEX IF NOT EXISTS idx_clinic_reports_review
    ON clinic_reports (review_status) WHERE review_status = 'review';

-- Live view: test rows excluded here, so no live query can
-- accidentally show them (same pattern as v_disease_reports_live).
CREATE OR REPLACE VIEW v_clinic_reports_live AS
SELECT * FROM clinic_reports WHERE is_test = FALSE;

INSERT INTO schema_migrations (version) VALUES ('005_live_data')
ON CONFLICT (version) DO NOTHING;
