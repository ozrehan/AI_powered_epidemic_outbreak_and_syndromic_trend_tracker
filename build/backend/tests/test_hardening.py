"""Stage 6 hardening tests — run with:
    ~/.venv-day1/bin/python -m pytest build/backend/tests/test_hardening.py -v

What these tests cover (all real, run in this sandbox):
  password hashing/verification round-trip (bcrypt + pbkdf2 fallback),
  JWT issue/verify/expiry/missing-secret, registration rules,
  login success/failure/lockout/reset, role + district-scope matrix,
  rate-limiter behaviour, log redaction, backup/restore script syntax,
  migration 008 structural checks.

What they do NOT cover (no Postgres in the sandbox):
  PostgresUserStore SQL, the migration applied to a live database,
  pg_dump/psql actually running. Those are stated as NOT verified
  in docs/HARDENING.md. Auth logic is tested against
  InMemoryUserStore, which implements the same UserStore interface.
"""

import io
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent.parent
sys.path.insert(0, str(BACKEND))

os.environ.setdefault("JWT_SECRET", "test-secret-for-hardening-tests-only-0123456789")

import auth_users
import logging_config
import rate_limit
from auth_users import (
    InMemoryUserStore,
    User,
    check_district_scope,
    create_token,
    decode_token,
    get_jwt_secret,
    hash_password,
    is_locked_out,
    login,
    register_user,
    validate_password,
    verify_password,
)
from logging_config import redact_text, setup_logging
from rate_limit import RateLimitExceeded, RateLimiter


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------
def make_store_with_admin():
    store = InMemoryUserStore()
    admin = User(email="admin@example.in", name="Admin",
                 password_hash=hash_password("AdminPass123"), role="admin")
    store.create(admin)
    return store, admin


def make_user(store, email="officer@example.in", role="district_officer",
              district="Pune", state="Maharashtra", password="OfficerPass123"):
    admin = store.get_by_email("admin@example.in")
    return register_user(store, admin=admin, email=email, name="Test User",
                         password=password, role=role, district=district,
                         state_ut=state)


# ------------------------------------------------------------------
# Password hashing
# ------------------------------------------------------------------
def test_hash_verify_round_trip_bcrypt():
    h = hash_password("CorrectHorse123")
    assert h.startswith("bcrypt$")
    assert verify_password("CorrectHorse123", h) is True
    assert verify_password("correcthorse123", h) is False
    assert verify_password("CorrectHorse124", h) is False


def test_hash_is_not_the_password():
    h = hash_password("SecretPass123")
    assert "SecretPass123" not in h


def test_pbkdf2_fallback_round_trip(monkeypatch):
    monkeypatch.setattr(auth_users, "_bcrypt", None)
    h = hash_password("FallbackPass123")
    assert h.startswith("pbkdf2$")
    assert verify_password("FallbackPass123", h) is True
    assert verify_password("FallbackPass124", h) is False


def test_password_rules():
    validate_password("Abcdefgh12")  # exactly 10, letter + digit: ok
    for bad in ("short1", "abcdefghij", "1234567890", ""):
        with pytest.raises(ValueError):
            validate_password(bad)


# ------------------------------------------------------------------
# JWT
# ------------------------------------------------------------------
def test_jwt_round_trip_and_expiry():
    store, _ = make_store_with_admin()
    user = make_user(store)
    token = create_token(user.to_public_dict())
    payload = decode_token(token)
    assert payload["sub"] == "officer@example.in"
    assert payload["role"] == "district_officer"
    assert payload["district"] == "Pune"
    # Expired token is rejected.
    expired = create_token(user.to_public_dict(), expires_minutes=-1)
    with pytest.raises(ValueError):
        decode_token(expired)
    # Tampered token is rejected.
    with pytest.raises(ValueError):
        decode_token(token[:-4] + "xxxx")


def test_missing_jwt_secret_refuses(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError):
        get_jwt_secret()


# ------------------------------------------------------------------
# Registration
# ------------------------------------------------------------------
def test_register_admin_only():
    store, _ = make_store_with_admin()
    officer = make_user(store)
    with pytest.raises(PermissionError):
        register_user(store, admin=officer, email="x@example.in", name="X",
                      password="SomePass123", role="viewer")


def test_register_duplicate_and_role_rules():
    store, admin = make_store_with_admin()
    make_user(store, email="dup@example.in")
    with pytest.raises(ValueError):  # duplicate email
        register_user(store, admin=admin, email="dup@example.in", name="D",
                      password="SomePass123", role="viewer")
    with pytest.raises(ValueError):  # unknown role
        register_user(store, admin=admin, email="n@example.in", name="N",
                      password="SomePass123", role="superuser")
    with pytest.raises(ValueError):  # district role without district
        register_user(store, admin=admin, email="n@example.in", name="N",
                      password="SomePass123", role="district_officer")
    with pytest.raises(ValueError):  # state role without state
        register_user(store, admin=admin, email="n@example.in", name="N",
                      password="SomePass123", role="state_officer")
    with pytest.raises(ValueError):  # weak password
        register_user(store, admin=admin, email="n@example.in", name="N",
                      password="short", role="viewer")


# ------------------------------------------------------------------
# Login + lockout
# ------------------------------------------------------------------
def test_login_success_returns_token_without_hash():
    store, _ = make_store_with_admin()
    make_user(store)
    token, public = login(store, "officer@example.in", "OfficerPass123", ip="1.2.3.4")
    assert decode_token(token)["sub"] == "officer@example.in"
    assert "password_hash" not in public
    assert "password" not in json.dumps(public)


def test_login_wrong_password_and_unknown_email_same_message():
    store, _ = make_store_with_admin()
    make_user(store)
    with pytest.raises(ValueError, match="Incorrect email or password"):
        login(store, "officer@example.in", "WrongPass123", ip="1.2.3.4")
    with pytest.raises(ValueError, match="Incorrect email or password"):
        login(store, "nobody@example.in", "WrongPass123", ip="1.2.3.4")


def test_login_lockout_after_5_failures_then_reset():
    store, _ = make_store_with_admin()
    make_user(store)
    for _ in range(5):
        with pytest.raises(ValueError, match="Incorrect email or password"):
            login(store, "officer@example.in", "WrongPass123", ip="1.2.3.4")
    assert is_locked_out(store, "officer@example.in", "1.2.3.4") is True
    # 6th attempt, even with the RIGHT password, is locked out.
    with pytest.raises(ValueError, match="Too many failed"):
        login(store, "officer@example.in", "OfficerPass123", ip="1.2.3.4")
    # A different IP is NOT locked out (lockout is per IP+email).
    assert is_locked_out(store, "officer@example.in", "9.9.9.9") is False
    # Age the failures past the 15-minute window: lockout clears.
    for attempt in store.attempts:
        attempt["at"] -= 16 * 60
    assert is_locked_out(store, "officer@example.in", "1.2.3.4") is False
    token, _ = login(store, "officer@example.in", "OfficerPass123", ip="1.2.3.4")
    assert token


def test_login_deactivated_account_refused():
    store, _ = make_store_with_admin()
    user = make_user(store)
    user.active = False
    with pytest.raises(PermissionError):
        login(store, "officer@example.in", "OfficerPass123", ip="1.2.3.4")


# ------------------------------------------------------------------
# Role + district scope matrix
# ------------------------------------------------------------------
@pytest.mark.parametrize("role,district,state,ok", [
    ("admin", "Pune", "Maharashtra", True),
    ("admin", "Nagpur", "Telangana", True),
    ("district_officer", "Pune", "Maharashtra", True),
    ("district_officer", "Nagpur", "Maharashtra", False),
    ("district_officer", "Pune", "Telangana", False),
    ("clinic_staff", "Pune", "Maharashtra", True),
    ("clinic_staff", "Nagpur", "Maharashtra", False),
    ("state_officer", "Pune", "Maharashtra", True),
    ("state_officer", "Nagpur", "Maharashtra", True),
    ("state_officer", "Hyderabad", "Telangana", False),
])
def test_district_scope_matrix(role, district, state, ok):
    user = {"email": "u@example.in", "role": role,
            "district": "Pune" if role in ("district_officer", "clinic_staff") else None,
            "state_ut": "Maharashtra"}
    if ok:
        check_district_scope(user, district, state)
    else:
        with pytest.raises(PermissionError):
            check_district_scope(user, district, state)


def test_require_role_allow_deny_matrix():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from auth_users import require_role

    app = FastAPI()

    @app.get("/admin-only")
    def admin_only(user=__import__("fastapi").Depends(require_role("admin"))):
        return {"email": user["email"]}

    client = TestClient(app)
    store, _ = make_store_with_admin()
    admin = store.get_by_email("admin@example.in")
    officer = make_user(store)
    admin_token = create_token(admin.to_public_dict())
    officer_token = create_token(officer.to_public_dict())

    assert client.get("/admin-only", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 200
    assert client.get("/admin-only", headers={"Authorization": f"Bearer {officer_token}"}).status_code == 403
    assert client.get("/admin-only").status_code == 401
    assert client.get("/admin-only", headers={"Authorization": "Bearer garbage"}).status_code == 401


# ------------------------------------------------------------------
# Rate limiter
# ------------------------------------------------------------------
def test_rate_limiter_blocks_at_limit_and_resets():
    clock = [1000.0]
    limiter = RateLimiter(5, 60, clock=lambda: clock[0])
    for _ in range(5):
        assert limiter.allow("1.2.3.4") is True
    assert limiter.remaining("1.2.3.4") == 0
    with pytest.raises(RateLimitExceeded) as exc:
        limiter.allow("1.2.3.4")
    assert exc.value.retry_after > 0
    # Another key is unaffected.
    assert limiter.allow("9.9.9.9") is True
    # After the window passes, the key works again.
    clock[0] += 61
    assert limiter.allow("1.2.3.4") is True
    # Explicit reset works too.
    limiter.reset("9.9.9.9")
    assert limiter.remaining("9.9.9.9") == 5


def test_login_key_differs_by_ip_and_email():
    assert rate_limit.login_key("A@Example.in", "1.1.1.1") != rate_limit.login_key("A@Example.in", "2.2.2.2")
    assert rate_limit.login_key("a@example.in", "1.1.1.1") != rate_limit.login_key("b@example.in", "1.1.1.1")


# ------------------------------------------------------------------
# Logging redaction
# ------------------------------------------------------------------
def test_log_redaction():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging_config.JsonFormatter())
    logger = logging.getLogger("test-redaction")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.info("login attempt", extra={
        "actor": "officer@example.in",
        "password": "SecretPass123",
        "token": "eyJhbGciOiJIUzI1NiJ9.abc",
        "phone": "9876543210",
        "state": "Maharashtra",
    })
    logger.info("called 9876543210 about +919876543210")
    lines = [json.loads(line) for line in stream.getvalue().splitlines()]
    first, second = lines
    assert first["password"] == "***REDACTED***"
    assert first["token"] == "***REDACTED***"
    assert first["phone"] == "***REDACTED***"
    assert first["state"] == "Maharashtra"  # non-sensitive fields pass through
    assert "9876543210" not in second["msg"]
    assert "***PHONE***" in second["msg"]


def test_setup_logging_writes_json_to_file(tmp_path):
    log_file = tmp_path / "app.log"
    logger = setup_logging("test-setup", log_file=str(log_file))
    logger.info("hello", extra={"rows": 3})
    for handler in logger.handlers:
        handler.flush()
    content = log_file.read_text(encoding="utf-8")
    entry = json.loads(content.strip().splitlines()[-1])
    assert entry["msg"] == "hello" and entry["rows"] == 3 and entry["level"] == "INFO"


# ------------------------------------------------------------------
# Migration 008 + scripts (structural, no live Postgres)
# ------------------------------------------------------------------
def test_migration_008_structure():
    sql = (REPO / "db" / "migrations" / "008_users_hardening.sql").read_text(encoding="utf-8")
    for table in ("CREATE TABLE IF NOT EXISTS users",
                  "CREATE TABLE IF NOT EXISTS login_attempts",
                  "CREATE TABLE IF NOT EXISTS audit_log"):
        assert table in sql
    for col in ("email            TEXT NOT NULL UNIQUE", "password_hash",
                "phone_encrypted  BYTEA", "consent", "active"):
        assert col in sql
    for role in ("district_officer", "clinic_staff", "state_officer", "admin", "viewer"):
        assert f"'{role}'" in sql
    # No seeded users, no demo accounts, no default password — ever.
    # (Strip -- comments first: the header itself says "no demo accounts".)
    code = "\n".join(line for line in sql.splitlines()
                     if not line.strip().startswith("--"))
    lowered = code.lower()
    assert "insert into users" not in lowered
    assert "demo" not in lowered
    assert "password123" not in lowered and "admin123" not in lowered


def test_backup_restore_scripts_syntax():
    for script in ("scripts/backup.sh", "scripts/restore.sh"):
        result = subprocess.run(["bash", "-n", str(REPO / script)],
                                capture_output=True, text=True)
        assert result.returncode == 0, f"{script}: {result.stderr}"


def test_create_admin_never_takes_password_as_arg():
    src = (REPO / "scripts" / "create_admin.py").read_text(encoding="utf-8")
    assert "getpass" in src
    assert "--password" not in src
    assert "users table is empty" in src or "table is EMPTY" in src
