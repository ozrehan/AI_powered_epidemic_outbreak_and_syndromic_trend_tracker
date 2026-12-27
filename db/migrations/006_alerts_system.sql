-- 006_alerts_system.sql — Stage 4 alert system (TEST MODE)
-- PostgreSQL 16. Applied by db/migrate.py, in order.
-- Records itself in schema_migrations; re-running is a no-op.
--
-- Replaces the legacy prototype: the Day 3 `alerts` table
-- (003_model_runs_alerts.sql) and build/backend/sms.py stay
-- untouched for reference; the new system lives in `alerts_v2`
-- and the tables below. Nothing here sends a message: sending
-- is governed by sending_config + SMS_TEST_MODE (see
-- build/backend/sms_provider.py and docs/ALERTS.md). All
-- messages are logged to message_outbox first.
--
-- Design notes:
-- * One OPEN alert per district + disease + period: enforced by
--   the partial unique index idx_alerts_v2_one_open. A repeat
--   trigger for the same period UPDATES the open alert (counts,
--   reason, level) — it never creates a duplicate.
-- * Test/synthetic alerts carry is_test = true and are excluded
--   from any live view by the application, exactly like
--   disease_reports.is_test in 001_init.sql. A test alert can
--   never trigger a real message: the providers refuse to send
--   when is_test is true unless live mode is explicitly enabled
--   AND credentials exist (see sms_provider.py).
-- * No patient data is stored anywhere: aggregate counts only.
-- * phone_encrypted is a placeholder column: phone numbers must
--   be encrypted at rest before this goes live (e.g. pgcrypto
--   or application-level encryption). Until then, store only
--   verified staff numbers and never log full numbers — the
--   providers log masked numbers only.
-- * sending_config is key/value so an admin can change caps and
--   the pause switch without a code deploy. Defaults are seeded
--   below; see docs/ALERTS.md for what each default means.

CREATE TABLE IF NOT EXISTS alert_rules (
    id            SERIAL PRIMARY KEY,
    -- Scope: which district/disease (or facility) this rule fires for.
    -- NULL district_id = applies to every district in the state.
    district_id   INT REFERENCES districts (id),
    district_name TEXT,                    -- denormalised, for display
    state_ut      TEXT,
    disease       TEXT,                    -- NULL = every disease
    facility_id   INT,                     -- NULL = district-level rule
    -- Trigger: 'clinic_baseline' | 'forecast_risk' | 'idsp_confirmed'
    trigger_type  TEXT NOT NULL CHECK (trigger_type IN
                      ('clinic_baseline', 'forecast_risk', 'idsp_confirmed')),
    -- Threshold: meaning depends on trigger_type —
    --   clinic_baseline: cases in one day that fire a Warning
    --                    (default 10; see docs/ALERTS.md)
    --   forecast_risk:   outbreak probability 0..1 (default 0.5,
    --                    PLACEHOLDER pending the Stage 2 backtest)
    --   idsp_confirmed:  confirmed cases in the period (default 1)
    threshold     NUMERIC NOT NULL,
    min_count     INT NOT NULL DEFAULT 1,  -- never fire below this count
    level         TEXT NOT NULL DEFAULT 'Warning'
                  CHECK (level IN ('Watch', 'Warning', 'Urgent')),
    enabled       BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by    TEXT,                    -- admin username
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_alert_rules_scope
    ON alert_rules (trigger_type, district_id, disease);

-- Admin-editable defaults. These numbers are defaults, NOT
-- measured science — see docs/ALERTS.md. An admin edits them
-- in the rules API (PUT /alerts/v2/rules/{id}); no code change.
INSERT INTO alert_rules
    (district_id, district_name, state_ut, disease, facility_id,
     trigger_type, threshold, min_count, level, enabled)
VALUES
    (NULL, NULL, NULL, NULL, NULL, 'clinic_baseline', 10, 10, 'Warning', TRUE),
    (NULL, NULL, NULL, NULL, NULL, 'clinic_baseline', 50, 50, 'Urgent', TRUE),
    (NULL, NULL, NULL, NULL, NULL, 'forecast_risk', 0.5, 1, 'Warning', TRUE),
    (NULL, NULL, NULL, NULL, NULL, 'idsp_confirmed', 1, 1, 'Watch', TRUE)
ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS alerts_v2 (
    id              SERIAL PRIMARY KEY,
    district_id     INT REFERENCES districts (id),
    district_name   TEXT NOT NULL,
    state_ut        TEXT NOT NULL,
    disease         TEXT NOT NULL,
    period_start    DATE NOT NULL,         -- first day of the alert period
    period_end      DATE NOT NULL,         -- last day of the alert period
    level           TEXT NOT NULL CHECK (level IN ('Watch', 'Warning', 'Urgent')),
    status          TEXT NOT NULL DEFAULT 'new' CHECK (status IN
                        ('new', 'acknowledged', 'investigating', 'closed', 'false_alarm')),
    plain_reason    TEXT NOT NULL,         -- plain-language reason, shown to officers
    counts_json     JSONB NOT NULL DEFAULT '{}'::jsonb,
                        -- e.g. {"cases_today": 12, "baseline_4w_avg": 4.0,
                        --       "forecast_probability": 0.62}
    data_dates      TEXT,                  -- dates the counts come from, e.g. '2026-12-20..2026-12-25'
    source          TEXT NOT NULL,         -- 'clinic' | 'forecast' | 'idsp' | 'test'
    is_test         BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    acknowledged_at TIMESTAMPTZ,
    acknowledged_by TEXT,
    closed_at       TIMESTAMPTZ
);

-- One OPEN alert per district + disease + period. 'closed' and
-- 'false_alarm' are not open, so a later period (or a re-trigger
-- after closure) may create a new alert; while one is open, a
-- repeat trigger must UPDATE it instead.
CREATE UNIQUE INDEX IF NOT EXISTS idx_alerts_v2_one_open
    ON alerts_v2 (district_id, disease, period_start)
    WHERE status IN ('new', 'acknowledged', 'investigating');

CREATE INDEX IF NOT EXISTS idx_alerts_v2_filter
    ON alerts_v2 (state_ut, district_name, disease, level, status, created_at DESC);

CREATE TABLE IF NOT EXISTS alert_audit (
    id        SERIAL PRIMARY KEY,
    alert_id  INT NOT NULL REFERENCES alerts_v2 (id) ON DELETE CASCADE,
    actor     TEXT NOT NULL,               -- username / role
    action    TEXT NOT NULL,               -- 'created' | 'acknowledged' |
                        -- 'investigating' | 'closed' | 'false_alarm' |
                        -- 'escalated' | 'level_changed' | 'note'
    note      TEXT,
    at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_alert_audit_alert
    ON alert_audit (alert_id, at);

CREATE TABLE IF NOT EXISTS alert_recipients (
    id              SERIAL PRIMARY KEY,
    user_id         TEXT,                  -- app user id, when the recipient is a user
    facility_id     INT,                   -- facility the recipient belongs to
    name            TEXT NOT NULL,
    phone_encrypted TEXT,                  -- ENCRYPT before live use (see header note)
    email           TEXT,
    role            TEXT,                  -- 'district_officer' | 'state_officer' | 'admin' | ...
    state_ut        TEXT,
    district_name   TEXT,
    consent         BOOLEAN NOT NULL DEFAULT FALSE,  -- consented to SMS alerts
    opted_out       BOOLEAN NOT NULL DEFAULT FALSE,  -- opt-out always wins over consent
    verified        BOOLEAN NOT NULL DEFAULT FALSE,  -- phone number verified
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_alert_recipients_scope
    ON alert_recipients (state_ut, district_name, role);

CREATE TABLE IF NOT EXISTS message_outbox (
    id              SERIAL PRIMARY KEY,
    alert_id        INT REFERENCES alerts_v2 (id) ON DELETE SET NULL,
    channel         TEXT NOT NULL CHECK (channel IN ('sms', 'email')),
    recipient       TEXT NOT NULL,         -- masked phone / email in logs; full value only in DB
    template_id     TEXT,                  -- TRAI DLT template id (SMS) / template name (email)
    sender_id       TEXT,                  -- TRAI DLT sender id (SMS) / from address (email)
    body            TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'queued' CHECK (status IN
                        ('queued', 'sent', 'delivered', 'failed', 'test-logged')),
    provider_msg_id TEXT,
    attempts        INT NOT NULL DEFAULT 0,
    next_retry_at   TIMESTAMPTZ,
    cost_estimate   NUMERIC,               -- rupees; SMS only, estimate, see docs/ALERTS.md
    is_test         BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_outbox_alert_status
    ON message_outbox (alert_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS alert_escalations (
    id            SERIAL PRIMARY KEY,
    alert_id      INT NOT NULL REFERENCES alerts_v2 (id) ON DELETE CASCADE,
    escalated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    escalated_to  TEXT NOT NULL,           -- e.g. 'state_officer:Maharashtra'
    reason        TEXT NOT NULL,           -- e.g. 'Urgent unacknowledged for 2h'
    outbox_id     INT REFERENCES message_outbox (id)
);

CREATE TABLE IF NOT EXISTS sending_config (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Defaults (admin-editable via PUT /alerts/v2/rules or directly).
-- paused=true queues everything and sends nothing.
-- daily_cap: rupees per day across all SMS (default Rs 500).
-- per_recipient_rate_limit: max SMS per recipient per day (default 5).
-- urgent_escalation_hours: unacknowledged Urgent escalates after this (default 2).
INSERT INTO sending_config (key, value) VALUES
    ('paused', 'false'),
    ('daily_cap', '500'),
    ('per_recipient_rate_limit', '5'),
    ('urgent_escalation_hours', '2'),
    ('sms_cost_per_message', '0.20')
ON CONFLICT (key) DO NOTHING;

INSERT INTO schema_migrations (version) VALUES ('006_alerts_system')
ON CONFLICT (version) DO NOTHING;
