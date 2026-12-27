-- 001_init.sql — Phase 1 data foundation (epidemic tracker product)
-- PostgreSQL 16 + TimescaleDB. Applied by db/migrate.py, in order.
-- Records itself in schema_migrations; re-running is a no-op.
--
-- Design notes (see db/README.md for the full reasoning):
-- * disease_reports is the live table. A missing week means UNKNOWN,
--   never zero — no zero-filled rows are ever written here.
-- * Duplicate outbreak reports are KEPT. Exact duplicates (whole row
--   identical) and same-key duplicates (same date+state+district+
--   disease) are flagged, not deleted: they may be separate outbreaks.
-- * Outliers are FLAGGED, never deleted.
-- * Test/synthetic rows carry is_test = true and are excluded from
--   the live view v_disease_reports_live by the database itself,
--   not only by application code.
-- * No patient data is stored anywhere in this schema: aggregate
--   counts only, as required by the product spec.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Sources of data. One row per dataset version / import source.
CREATE TABLE IF NOT EXISTS sources (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL,              -- e.g. 'epiclim_clean.csv'
    kind          TEXT NOT NULL,              -- 'epiclim' | 'idsp-pdf' | 'clinic' | 'ihp-export'
    source_url    TEXT,                       -- where it came from
    fetched_date  DATE,                       -- when it was obtained
    licence_note  TEXT,                       -- licence / terms, see LICENSES.md
    file_md5      TEXT,                       -- MD5 of the file, when it is a file
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Districts, mapped to LGD (Local Government Directory) codes.
-- district_original is the name exactly as it appears in the source
-- file; district_canonical is the LGD name it was matched to.
-- lgd_code is NULL when the district could not be matched — never
-- guessed. mapping_status is 'matched' | 'ambiguous' | 'unmatched' |
-- 'unconfirmed'. Unmatched/ambiguous districts are listed in
-- db/district_mapping_review.csv for a human to resolve.
CREATE TABLE IF NOT EXISTS districts (
    id                SERIAL PRIMARY KEY,
    lgd_code          TEXT,                   -- official LGD district code, NULL if unmatched
    state_ut          TEXT NOT NULL,
    district_original TEXT NOT NULL,
    district_canonical TEXT,
    latitude          DOUBLE PRECISION,
    longitude         DOUBLE PRECISION,
    mapping_status    TEXT NOT NULL DEFAULT 'unconfirmed'
                      CHECK (mapping_status IN ('matched', 'ambiguous', 'unmatched', 'unconfirmed')),
    mapping_source    TEXT,                   -- e.g. 'LGD download 2026-12-25 (ramseraph mirror)'
    valid_from        DATE,
    valid_to          DATE,
    UNIQUE (state_ut, district_original)
);

-- Disease reports: one row = one reported outbreak week for one
-- district and one disease. These are REPORTED outbreaks, not a
-- complete case count.
CREATE TABLE IF NOT EXISTS disease_reports (
    id                   BIGSERIAL PRIMARY KEY,
    report_date          DATE NOT NULL,      -- Monday of that week
    report_year          INT NOT NULL,
    report_week          INT NOT NULL,       -- week number in the year (1-53)
    district_id          INT NOT NULL REFERENCES districts (id),
    disease              TEXT NOT NULL,
    cases                INT NOT NULL CHECK (cases >= 0),
    deaths               INT CHECK (deaths >= 0),
    preci                DOUBLE PRECISION,   -- precipitation, mm (see docs: units note)
    lai                  DOUBLE PRECISION,   -- Leaf Area Index, vegetation proxy
    temp_k               DOUBLE PRECISION,   -- temperature, Kelvin
    is_test              BOOLEAN NOT NULL DEFAULT FALSE,
    source_id            INT REFERENCES sources (id),
    source_page          TEXT,               -- page / row reference in the source
    duplicate_flag       TEXT NOT NULL DEFAULT 'none'
                         CHECK (duplicate_flag IN ('none', 'exact', 'same-key')),
    duplicate_group_id   TEXT,               -- shared by all rows in one duplicate group
    outlier_flag         BOOLEAN NOT NULL DEFAULT FALSE,
    outlier_reason       TEXT,               -- e.g. 'cases > 10000' / '>10x 52w median'
    deaths_exceeds_cases BOOLEAN NOT NULL DEFAULT FALSE,
    temp_flag            TEXT,               -- e.g. 'implausible: -13.5C' (flagged, never dropped)
    review_status        TEXT NOT NULL DEFAULT 'ok'
                         CHECK (review_status IN ('ok', 'review')),
    row_hash             TEXT NOT NULL,      -- sha256 of the canonical row content
    occurrence           INT NOT NULL DEFAULT 1,  -- nth identical row in its file
    load_run_id          INT,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (row_hash, occurrence)
);

CREATE INDEX IF NOT EXISTS idx_reports_district_disease_date
    ON disease_reports (district_id, disease, report_date);

-- TimescaleDB hypertable (production: the docker-compose image
-- includes TimescaleDB). If the extension is NOT installed, the
-- table stays a plain Postgres table and loading still works — the
-- loader and tests do not depend on the hypertable. This keeps a
-- plain-Postgres machine usable; production must use the
-- TimescaleDB image (see db/README.md).
DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS timescaledb;
    PERFORM create_hypertable('disease_reports', 'report_date', if_not_exists => TRUE);
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'TimescaleDB not available (%), disease_reports stays a plain table', SQLERRM;
END $$;
CREATE INDEX IF NOT EXISTS idx_reports_date
    ON disease_reports (report_date);
CREATE INDEX IF NOT EXISTS idx_reports_review
    ON disease_reports (review_status) WHERE review_status = 'review';

-- Live view: test/synthetic rows are excluded HERE, so no live
-- query can accidentally show them even if the app forgets the filter.
CREATE OR REPLACE VIEW v_disease_reports_live AS
SELECT * FROM disease_reports WHERE is_test = FALSE;

-- Every load of a file, successful or not.
CREATE TABLE IF NOT EXISTS load_runs (
    id            SERIAL PRIMARY KEY,
    source_id     INT REFERENCES sources (id),
    file_path     TEXT NOT NULL,
    file_md5      TEXT NOT NULL,
    rows_read     INT NOT NULL DEFAULT 0,
    rows_loaded   INT NOT NULL DEFAULT 0,
    rows_skipped_already_present INT NOT NULL DEFAULT 0,
    rows_rejected INT NOT NULL DEFAULT 0,
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at   TIMESTAMPTZ,
    status        TEXT NOT NULL DEFAULT 'running'
                  CHECK (status IN ('running', 'ok', 'failed', 'skipped-already-loaded')),
    run_by        TEXT,
    notes         TEXT
);

INSERT INTO schema_migrations (version) VALUES ('001_init')
ON CONFLICT (version) DO NOTHING;
