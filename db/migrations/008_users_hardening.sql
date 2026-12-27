-- 008_users_hardening.sql — Stage 6 (Hardening and pilot)
-- Postgres users, login-attempt tracking and audit log.
-- Applied by db/migrate.py, in order. No demo accounts, no default
-- passwords, no seeded users: the users table starts EMPTY. The
-- first admin is created only by scripts/create_admin.py, which
-- prompts for a password interactively.
--
-- Security notes (see docs/HARDENING.md):
-- * password_hash holds a bcrypt hash ($2b$), never a password.
--   Hashing is done in build/backend/auth_users.py (bcrypt 4.1.3,
--   gensalt(rounds=12)); the database never sees a plaintext password.
-- * phone_encrypted holds an ENCRYPTED phone number, not plaintext.
--   The value is encrypted by the application before insert
--   (Fernet key from env PHONE_ENCRYPTION_KEY); the column is BYTEA
--   so a plaintext phone can never be stored here by accident.
--   If no encryption key is configured, the application stores NULL
--   and refuses to save a phone number.
-- * consent records that the user agreed to their contact details
--   being used for outbreak alerts (true/false + when). No consent,
--   no SMS/phone contact.
-- * audit_log is append-only by convention: application code only
--   INSERTs; no UPDATE/DELETE grants are given to the app role
--   (see docs/DEPLOYMENT.md — create a least-privilege DB user).
-- * login_attempts is the Postgres-backed record for the login
--   rate limit (5 failed attempts per 15 minutes per IP+email,
--   see build/backend/rate_limit.py). Old rows are pruned by the
--   application, not by a trigger, so a failed login never depends
--   on a background job.

CREATE TABLE IF NOT EXISTS users (
    id               SERIAL PRIMARY KEY,
    email            TEXT NOT NULL UNIQUE,          -- login name; lowercased by the app
    name             TEXT NOT NULL,
    password_hash    TEXT NOT NULL,                 -- bcrypt $2b$ hash, never plaintext
    role             TEXT NOT NULL
                     CHECK (role IN ('district_officer', 'clinic_staff',
                                     'state_officer', 'admin', 'viewer')),
    district         TEXT,                          -- scope: district this user may act on
    state_ut         TEXT,                          -- scope: state/UT this user may act on
    phone_encrypted  BYTEA,                         -- Fernet-encrypted phone, or NULL
    consent          BOOLEAN NOT NULL DEFAULT FALSE, -- agreed to alert contact
    consent_at       TIMESTAMPTZ,                   -- when consent was given
    active           BOOLEAN NOT NULL DEFAULT TRUE, -- false = login refused
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_login_at    TIMESTAMPTZ,
    -- Scope rules, enforced by the database as well as the app:
    -- district_officer and clinic_staff MUST have a district;
    -- state_officer MUST have a state; admin/viewer need no scope.
    CHECK (role NOT IN ('district_officer', 'clinic_staff') OR district IS NOT NULL),
    CHECK (role <> 'state_officer' OR state_ut IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users (email);
CREATE INDEX IF NOT EXISTS idx_users_role_state ON users (role, state_ut);

-- One row per login attempt. Successful attempts are kept too
-- (success = true) so a successful login resets the failure count
-- by query, not by deleting history.
CREATE TABLE IF NOT EXISTS login_attempts (
    id           SERIAL PRIMARY KEY,
    email        TEXT NOT NULL,                     -- lowercased, as typed
    ip_address   INET,                              -- client IP, or NULL if unknown
    attempted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    success      BOOLEAN NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_login_attempts_email_time
    ON login_attempts (email, attempted_at DESC);
CREATE INDEX IF NOT EXISTS idx_login_attempts_ip_time
    ON login_attempts (ip_address, attempted_at DESC);

-- Append-only audit log. actor is the user's email (or 'system' /
-- 'anonymous' for unauthenticated actions). resource is a plain
-- description such as 'alert:12' or 'user:vaishnavi@example.in'.
CREATE TABLE IF NOT EXISTS audit_log (
    id         SERIAL PRIMARY KEY,
    actor      TEXT NOT NULL,                       -- who did it (email)
    action     TEXT NOT NULL,                       -- e.g. 'login', 'alert.acknowledge', 'user.create'
    resource   TEXT,                                -- what it acted on, if any
    ip_address INET,
    at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_audit_log_actor_time
    ON audit_log (actor, at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_log_action_time
    ON audit_log (action, at DESC);

INSERT INTO schema_migrations (version) VALUES ('008_users_hardening')
ON CONFLICT (version) DO NOTHING;
