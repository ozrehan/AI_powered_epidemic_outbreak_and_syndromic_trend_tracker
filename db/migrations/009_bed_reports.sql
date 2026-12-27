-- 009_bed_reports.sql — Hospital bed reporting + bed surge alerts
-- PostgreSQL 16. Applied by db/migrate.py, in order.
--
-- What this adds:
-- * `bed_reports` — hospital-reported free-bed counts, a feed that is
--   SEPARATE from the EpiClim case data. Every row carries its source
--   ("hospital-reported free beds") and the date/time it was reported.
--   NO fake hospital data is seeded here — rows only ever come from a
--   hospital/state/admin user submitting a report, or a clearly
--   labelled TEST report (is_test = true).
-- * Bed alert rules in `alert_rules` (trigger_type 'bed_low' /
--   'bed_drop') and bed thresholds in `sending_config`.
-- * `alerts_v2.hospital_name` + a per-hospital open-alert index, so
--   one open bed alert exists per hospital + district + day (bed
--   alerts carry disease = 'Beds'). The old one-open-alert index is
--   narrowed to non-bed alerts so the two rules do not fight.
-- * The forecast-risk rule threshold is corrected from 0.5 to 0.10:
--   the Stage 2 model never outputs a probability above ~0.20 (top
--   live probability 0.19), so 0.5 could never fire. 0.10 is the
--   risk-map "higher" cut (see docs/FORECAST-RESULTS.md and
--   docs/ALERTS.md) — an admin-editable default, NOT a
--   backtest-optimised threshold: the backtest chose no operating
--   threshold (pooled PR-AUC 0.0476 only).
--
-- Rules (see docs/ALERTS.md for the full wording):
-- * Bed low (Urgent, SMS + email): free beds < 10% of total beds.
--   ONE clear rule — the "< 5 free beds" alternative was considered
--   and NOT used, so a small hospital with, say, 3 free of 20 total
--   (15%) does not fire on this rule. An admin can lower the
--   percentage if small hospitals must be covered.
-- * Bed drop (Warning, email only): free beds fell by > 50% vs the
--   previous report for the same hospital (and the low-beds rule did
--   not already fire — if both fire, the level is Urgent).
-- * Test rows (is_test = true) NEVER appear in live views and NEVER
--   trigger a real message: the providers refuse to send when
--   is_test is true, and GET /api/v2/beds excludes test rows unless
--   ?include_test=true is passed explicitly.

CREATE TABLE IF NOT EXISTS bed_reports (
    id              SERIAL PRIMARY KEY,
    hospital_name   TEXT NOT NULL,
    district_id     INT REFERENCES districts (id),
    district_name   TEXT NOT NULL,
    state_ut        TEXT NOT NULL,
    total_beds      INT NOT NULL CHECK (total_beds > 0),
    free_beds       INT NOT NULL CHECK (free_beds >= 0),
    icu_free_beds   INT CHECK (icu_free_beds IS NULL OR icu_free_beds >= 0),
    reported_at     TIMESTAMPTZ NOT NULL,
    reported_by     TEXT NOT NULL,
    source          TEXT NOT NULL DEFAULT 'hospital-reported free beds',
    is_test         BOOLEAN NOT NULL DEFAULT FALSE,
    duplicate_flag  BOOLEAN NOT NULL DEFAULT FALSE,
                        -- same hospital + district + calendar day as an
                        -- earlier report: flagged for review, NEVER
                        -- silently overwritten or dropped.
    review_note     TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (free_beds <= total_beds),
    CHECK (icu_free_beds IS NULL OR icu_free_beds <= total_beds)
);

CREATE INDEX IF NOT EXISTS idx_bed_reports_district
    ON bed_reports (state_ut, district_name, reported_at DESC);
CREATE INDEX IF NOT EXISTS idx_bed_reports_hospital
    ON bed_reports (district_id, reported_at DESC);
CREATE INDEX IF NOT EXISTS idx_bed_reports_live
    ON bed_reports (is_test, reported_at DESC);

-- Bed alert rules (admin-editable via PUT /alerts/v2/rules/{id}).
-- alert_rules.trigger_type is CHECK-constrained to three values in
-- migration 006, so the constraint is widened first.
ALTER TABLE alert_rules
    DROP CONSTRAINT IF EXISTS alert_rules_trigger_type_check;
ALTER TABLE alert_rules
    ADD CONSTRAINT alert_rules_trigger_type_check CHECK (trigger_type IN
        ('clinic_baseline', 'forecast_risk', 'idsp_confirmed',
         'bed_low', 'bed_drop'));

INSERT INTO alert_rules
    (district_id, district_name, state_ut, disease, facility_id,
     trigger_type, threshold, min_count, level, enabled)
VALUES
    (NULL, NULL, NULL, 'Beds', NULL, 'bed_low', 10, 1, 'Urgent', TRUE),
    (NULL, NULL, NULL, 'Beds', NULL, 'bed_drop', 50, 1, 'Warning', TRUE)
ON CONFLICT DO NOTHING;

-- Forecast-risk rule: 0.5 could never fire (model max ~0.20).
-- 0.10 = the risk-map "higher" cut. Only the placeholder row is
-- touched; an admin-edited threshold is left alone.
UPDATE alert_rules SET threshold = 0.10
WHERE trigger_type = 'forecast_risk' AND threshold = 0.5;

-- Bed thresholds + pause live in sending_config with the other
-- alert settings, so an admin changes them without a code deploy.
INSERT INTO sending_config (key, value) VALUES
    ('bed_free_pct_threshold', '10'),
    ('bed_drop_pct', '50')
ON CONFLICT (key) DO NOTHING;

-- One open bed alert per hospital + district + day. The existing
-- one-open-alert index would block two hospitals in the same
-- district on the same day, so it is narrowed to non-bed alerts
-- and a bed-specific index is added alongside it.
ALTER TABLE alerts_v2
    ADD COLUMN IF NOT EXISTS hospital_name TEXT;

DROP INDEX IF EXISTS idx_alerts_v2_one_open;
CREATE UNIQUE INDEX IF NOT EXISTS idx_alerts_v2_one_open
    ON alerts_v2 (district_id, disease, period_start)
    WHERE status IN ('new', 'acknowledged', 'investigating')
      AND (disease IS DISTINCT FROM 'Beds');
CREATE UNIQUE INDEX IF NOT EXISTS idx_alerts_v2_one_open_beds
    ON alerts_v2 (district_id, disease, period_start,
                  COALESCE(hospital_name, ''))
    WHERE status IN ('new', 'acknowledged', 'investigating')
      AND disease = 'Beds';

INSERT INTO schema_migrations (version) VALUES ('009_bed_reports')
ON CONFLICT (version) DO NOTHING;
