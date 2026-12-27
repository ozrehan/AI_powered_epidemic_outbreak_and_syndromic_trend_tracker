-- 010_hospital_infrastructure.sql — REAL hospital infrastructure (beds).
-- PostgreSQL 16. Applied by db/migrate.py, in order.
--
-- What this adds:
-- * `hospital_infrastructure` — total beds by facility type, STATE level
--   only, from Health Dynamics of India (MoHFW). Every row carries its
--   source, source URL, source date and as-on date. Nothing here is an
--   estimate: these are published bed counts, transcribed from the
--   source tables (see db/hospital_infrastructure.csv and
--   db/build_infrastructure_csv.py, which verifies every column sums
--   to the published All-India total before writing the CSV).
--
-- Sources loaded by db/load_infrastructure.py:
-- * HDI 2022-23, Annexure I (as on 31.03.2023): 36 States/UTs x 5 facility
--   types (PHC, CHC, SDH, DH, Medical College) = 180 rows. India total
--   8,18,661 beds. Maharashtra 62,289; Telangana 21,612.
-- * HDI 2024-25, Tables 6 & 7 (as on 31.03.2025): 36 x 7 facility types
--   = 252 rows. India total 10,31,914 beds. Maharashtra 73,466;
--   Telangana 29,063. This is the NEWEST source and the one the API
--   shows by default.
-- * ICU beds, national total only: 37,834 (HDI 2022-23 via Lok Sabha
--   Q.1000, 25 Jul 2025). There is NO state-wise ICU split in the
--   source, so it is one "All India" row — never apportioned to states.
--
-- What is NOT here, and why:
-- * NO district-level beds. No public district-level bed dataset
--   exists: the Dataful HMIS bed table (24764) is state-level only and
--   its download is login-gated (all direct download URLs return 404);
--   the district facility-count table (24760, 46,498 rows) counts
--   FACILITIES, not beds. HMIS monthly district data exists only as
--   per-district click-through downloads on hmis.mohfw.gov.in, not as
--   a bulk file. So district beds are never stored here — a district
--   panel shows the STATE total with its source, and says plainly
--   that the district figure is not measured.
-- * NO "beds free now". No public live bed-availability source exists.
--   Free beds come only from hospital reports (bed_reports, 009).
-- * NO facility counts: the HDI bed tables give beds only.
--
-- KNOWN SOURCE DISCREPANCY (kept as printed, not fixed): in HDI
-- 2022-23 Annexure I the Medical College column adds to 241,174 across
-- the 36 state rows, but the printed All-India total is 224,176 — short
-- by exactly 16,998, which is Maharashtra's Medical College figure.
-- The printed India total 8,18,661 follows the printed column totals.
-- Verified twice from the source PDF itself (proofs/...-q1000.pdf).
-- The loader reports this on every load; see docs/BED-SOURCES.md.

CREATE TABLE IF NOT EXISTS hospital_infrastructure (
    id              SERIAL PRIMARY KEY,
    source_name     TEXT NOT NULL,
    source_url      TEXT NOT NULL,
    source_date     DATE NOT NULL,
    as_on_date      DATE NOT NULL,
    state_ut        TEXT NOT NULL,
    district        TEXT,              -- always NULL: state-level source
    facility_type   TEXT NOT NULL,
    total_beds      INT,               -- NULL = "N App" (Not Applicable)
    facility_count  INT,               -- NULL: bed tables give beds only
    icu_beds        INT,               -- only the national ICU row
    note            TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_name, state_ut, facility_type)
);

CREATE INDEX IF NOT EXISTS idx_hosp_infra_state
    ON hospital_infrastructure (state_ut, as_on_date DESC);

INSERT INTO schema_migrations (version) VALUES ('010_hospital_infrastructure')
ON CONFLICT (version) DO NOTHING;
