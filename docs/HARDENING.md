# Hardening — Stage 6

What Stage 6 added, what is verified, what is not, and the exact
contracts for the coordinator to wire the new modules into `main.py`.
Nothing in `main.py`, `auth.py`, `database.py` or the frontend was
edited by this stage — wiring is the coordinator's job, using §4.

## 1. Files added (Stage 6 only)

| File | What it is |
|---|---|
| `db/migrations/008_users_hardening.sql` | `users`, `login_attempts`, `audit_log` tables |
| `build/backend/auth_users.py` | Postgres-backed users, login, JWT, role/scope checks (replaces demo-grade `auth.py`; `auth.py` untouched) |
| `build/backend/rate_limit.py` | In-memory + Postgres-backed rate limiting |
| `build/backend/logging_config.py` | Structured JSON logging with secret/PII redaction |
| `build/backend/tests/test_hardening.py` | 30 tests (see §3) |
| `scripts/backup.sh` / `scripts/restore.sh` | pg_dump backup (7-day retention) / destructive restore with confirmation |
| `scripts/create_admin.py` | Creates the FIRST admin only; interactive password prompt; refuses if any user exists |
| `docs/DEPLOYMENT.md` | Full deployment guide |
| `docs/USER-GUIDE.md` | One-page guide for district officers + clinic staff |

## 2. Decisions and numbers (so nobody has to guess later)

* **Password hashing: bcrypt 4.1.3 directly** (`gensalt(rounds=12)`),
  NOT passlib — passlib 1.7.4 is broken with bcrypt ≥ 4.1 (same
  finding as `auth.py`). Fallback: stdlib PBKDF2-HMAC-SHA256,
  600,000 iterations; hashes are scheme-tagged (`bcrypt$…` /
  `pbkdf2$…`) so either verifies.
* **JWT: PyJWT 2.10.1**, HS256, 8-hour expiry (`JWT_EXPIRE_MINUTES`,
  default 480). Secret ONLY from env `JWT_SECRET`; missing secret
  → `RuntimeError` at startup; in production mode a secret under
  32 chars is also refused.
* **Password rules:** minimum 10 characters, at least one letter
  and one digit. Enforced in `validate_password()` and at registration.
* **Login rate limit:** 5 failed attempts per 15 minutes per
  (IP + email) → locked out until the window passes. A successful
  login resets the count. Wrong email and wrong password give the
  SAME error message, so an attacker cannot learn which emails exist.
* **API rate limits:** 100 requests/min per IP (reads), 30/min per
  user (writes). `GET /health` is never rate-limited.
* **Roles:** `viewer` (read-only), `clinic_staff` (read + daily
  reports, own district), `district_officer` (read + reports +
  acknowledge alerts, own district), `state_officer` (read +
  acknowledge alerts, own state), `admin` (everything + user management).
* **Phone numbers:** stored only as `BYTEA phone_encrypted`
  (Fernet-encrypted by the app); without `PHONE_ENCRYPTION_KEY`
  the app stores NULL — a plaintext phone can never land in the DB.
* **Audit log:** append-only by convention; every login, failed
  login, lockout and user creation is recorded. The app role
  should have no DELETE on `audit_log` (see DEPLOYMENT.md §3).
* **Auth.py check (Phase 1):** verified — `auth.py` contains no
  demo accounts and no demo passwords (only comments saying so);
  its users live in a JSON file, which is why `auth_users.py`
  replaces it with Postgres. `auth.py` was NOT edited.

## 3. Test results (real output, sandbox, 25 Dec 2026)

Run: `~/.venv-day1/bin/python -m pytest build/backend/tests/test_hardening.py -q`

```
30 passed in 18.04s
```

Covered for real: bcrypt + PBKDF2 hash/verify round-trips, password
rules, JWT issue/verify/expiry/tamper/missing-secret, admin-only
registration, duplicate/role/district validation, login success
(token contains no hash), identical error for bad email vs bad
password, 5-failures → lockout, lockout is per-IP, lockout clears
after the 15-minute window, deactivated account refused, the full
role × district scope matrix (10 cases), `require_role` allow/deny
via FastAPI TestClient (admin 200, officer 403, no token 401, bad
token 401), rate limiter block/reset/window-expiry, login-key
separation, log redaction (password/token/phone redacted, normal
fields pass through), JSON log file output, migration 008
structure (tables, roles, no seeded users/demo/default password),
`bash -n` on both shell scripts, `create_admin.py` never taking a
password as an argument.

**NOT verified (no Postgres in the sandbox — stated plainly):**

* Migration 008 has never been applied to a live Postgres database.
  `psql`, `pg_dump` and `psycopg2` are all absent from the sandbox,
  so `PostgresUserStore`, `backup.sh` and `restore.sh` have only
  been syntax-checked, never run against a real database.
* Auth logic was tested against `InMemoryUserStore`, which
  implements the same `UserStore` interface — the SQL itself is
  untested. First live run must be: `python db/migrate.py` on a
  real Postgres, then `create_admin.py`, then a login.
* HTTPS is documentation only (sample Caddyfile/nginx in
  DEPLOYMENT.md §4). No domain, no certificate, no server.
* The frontend production build has not been run as part of this stage.

## 4. Coordinator wiring contracts (exact)

### 4.1 Swap auth in (replace `auth.py`, do not run both)

In `main.py`, at the top (imports are lazy-safe: `auth_users` does
not import FastAPI at module level except inside the dependency
factories):

```python
from auth_users import PostgresUserStore, register_user, login, require_role, require_permission, require_district_scope
from rate_limit import api_limiter, write_limiter, login_limiter, RateLimitExceeded
from logging_config import setup_logging

logger = setup_logging("epidemic-tracker")
store = PostgresUserStore()  # needs DATABASE_URL; raises RuntimeError if unset
```

Add the auth routes (new code, coordinator writes it — suggested shape):

```python
@app.post("/auth/login")
def auth_login(payload: LoginRequest, request: Request):
    ip = request.client.host if request.client else None
    try:
        token, public = login(store, payload.email, payload.password, ip=ip)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    return {"access_token": token, "token_type": "bearer", "user": public}

@app.post("/auth/register", status_code=201)
def auth_register(payload: RegisterRequest, user=Depends(require_role("admin"))):
    admin = store.get_by_email(user["email"])
    try:
        created = register_user(store, admin=admin, email=payload.email, name=payload.name,
                                password=payload.password, role=payload.role,
                                district=payload.district, state_ut=payload.state_ut,
                                consent=payload.consent)
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return created.to_public_dict()
```

Protect the write endpoints by adding a dependency — no other change
to their bodies:

```python
@app.post("/ingest", ...)      # add: user=Depends(require_role("admin"))
@app.post("/alerts/check", ...) # add: user=Depends(require_role("admin"))
@app.post("/lab-results", ...)  # add: user=Depends(require_role("admin"))
# Alert acknowledgement (when the endpoint exists):
#   user=Depends(require_district_scope(district, state_ut))
```

Read (GET) endpoints stay open for the pilot unless the coordinator
decides otherwise — `require_role("viewer", ...)` allows every role,
so adding it changes nothing for logged-in users and blocks anonymous
reads; that call is the coordinator's, not this stage's.

### 4.2 Rate limiting

* Login: enforced inside `auth_users.login()` via the
  `login_attempts` table (Postgres-backed, works across workers).
  No extra wiring needed.
* API/write limits: wrap endpoints with the dependency from
  `rate_limit.rate_limit_dependency`, e.g.
  `dependencies=[Depends(rate_limit_dependency(write_limiter, lambda r, u: u["email"]))]`
  on POST endpoints. Returns 429 + `Retry-After` header.
* The in-memory limiters are per-process; with multiple uvicorn
  workers the effective limit multiplies. For multi-worker
  deployments the Postgres login counting is the source of truth
  for login; API limits stay best-effort per worker (documented
  limitation — a Redis limiter is the future fix, not this stage).

### 4.3 Logging

Call `setup_logging("epidemic-tracker")` once at startup (see §4.1)
and use the returned logger. Log with structured extras, never
with passwords/tokens/phone numbers in the message:
`logger.info("ingest complete", extra={"rows": 12, "state": "Maharashtra"})`.
Redaction is a safety net, not permission to log secrets.

## 5. Health check — `GET /health` (does NOT exist yet)

Verified 25 Dec 2026: `main.py` has a health check only at `GET /`
(line 321, `HealthResponse`, 503 when Postgres is down). There is
no `/health` route. Add this router snippet to `main.py`
(coordinator's edit — this stage did not touch `main.py`):

```python
@app.get("/health")
def health_check():
    """Liveness for monitoring/load balancers. No auth, no rate limit.
    200 when Postgres answers, 503 when it does not."""
    try:
        db.ensure_connected()
    except RuntimeError:
        return JSONResponse(status_code=503,
                            content={"status": "degraded", "database": "down"})
    return {"status": "ok", "database": "up"}
```

Contract: `200 {"status": "ok", "database": "up"}` when healthy;
`503 {"status": "degraded", "database": "down"}` when Postgres is
unreachable. Response body is intentionally tiny and contains no
version, path or secret information.

## 6. Backup / restore contract

* `scripts/backup.sh`: `pg_dump --format=plain --no-owner
  --no-privileges "$DATABASE_URL" | gzip` → 
  `backups/epidemic-tracker-YYYYMMDD-HHMMSS.sql.gz`; keeps 7 days
  (`RETENTION_DAYS`), deletes older dumps; non-zero exit on failure.
  Needs `pg_dump` on PATH and `DATABASE_URL` (env or `.env`).
* `scripts/restore.sh <file> [--force]`: drops + recreates the
  database, then loads the dump. Without `--force` it asks the
  operator to type `RESTORE`; in production mode it additionally
  asks for the database name even with `--force`. Refuses to run
  without a file argument or without `psql`/`DATABASE_URL`.
* Both scripts only passed `bash -n` in the sandbox (no pg_dump/psql
  installed). First live restore test is a go-live checklist item.

## 7. Needs from the user (reported, not actioned)

* Hosting: where will this run — a college server, a cloud VM, or
  a laptop? Who owns the machine and who restarts it?
* Domain + HTTPS: a domain name (e.g. `tracker.<college>.ac.in`)
  is needed before the sample Caddyfile can become a real HTTPS setup.
* Who is the first admin (name + email) for `create_admin.py`?
* Who are the pilot district officers / clinic staff (names, emails,
  districts) so their accounts can be created with the right scope?
* A contact number for the user guide's "who to call when stuck"
  (currently a placeholder, not a real number).
* SMS alerts: Twilio account / sender number, or is the pilot
  email-only? (See `build/backend/SMS-SETUP.md`.)
