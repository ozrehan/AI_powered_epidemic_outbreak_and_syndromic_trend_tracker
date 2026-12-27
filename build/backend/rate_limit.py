"""Stage 6 — per-endpoint rate limiting.

Two layers, both testable without a database:

1. In-memory fixed-window limiter (:class:`RateLimiter`) — cheap,
   per-process. Good enough for a single-server pilot. It is NOT
   shared across workers: with uvicorn ``--workers N`` each worker
   has its own counters, so the effective limit is N x the limit.
   For a multi-worker deployment use the Postgres layer below.
2. Postgres-backed login counting (:func:`check_login_allowed`,
   :func:`record_login_attempt`) — reads/writes the
   ``login_attempts`` table from migration 008, so the 5-failures
   lockout holds across restarts and workers. This is what
   :mod:`auth_users` uses for login.

Defaults (documented here and in docs/HARDENING.md)
----------------------------------------------------
* Login: 5 failed attempts per 15 minutes per (IP + email),
  then locked out until the window passes. A successful login
  resets the count for that email (failures older than the
  window no longer count).
* General API: 100 requests per minute per IP.
* Ingest / write endpoints: 30 requests per minute per user.
* Health check (GET /health): not rate-limited — monitoring
  must be able to poll it freely.

The limits are deliberately plain fixed windows, not token
buckets: a district officer on a slow phone should be able to
reason why "try again in a minute" is the answer.
"""

import time
from collections import defaultdict

# --- Defaults (change in one place; docs quote these numbers) ---
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 15 * 60            # 15 minutes
API_LIMIT_PER_MINUTE = 100                # per IP, all GET endpoints
WRITE_LIMIT_PER_MINUTE = 30               # per user, POST/PUT/DELETE


class RateLimitExceeded(Exception):
    """Raised when a caller is over the limit. Carries retry_after seconds."""

    def __init__(self, retry_after: int):
        super().__init__(f"Rate limit exceeded. Retry in {retry_after} seconds.")
        self.retry_after = retry_after


class RateLimiter:
    """In-memory fixed-window limiter.

    ``allow(key)`` returns True and records the hit, or raises
    :class:`RateLimitExceeded`. ``key`` is usually an IP address,
    a user email, or ``f"{ip}:{endpoint}"``.
    """

    def __init__(self, max_requests: int, window_seconds: int,
                 clock=time.time):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock
        self._hits: dict[str, list[float]] = defaultdict(list)

    def _prune(self, key: str, now: float) -> list[float]:
        cutoff = now - self.window_seconds
        kept = [t for t in self._hits[key] if t > cutoff]
        self._hits[key] = kept
        return kept

    def allow(self, key: str) -> bool:
        """Record one request. True if within the limit, else raises."""
        now = self._clock()
        hits = self._prune(key, now)
        if len(hits) >= self.max_requests:
            retry_after = int(self.window_seconds - (now - hits[0])) + 1
            raise RateLimitExceeded(max(retry_after, 1))
        hits.append(now)
        return True

    def remaining(self, key: str) -> int:
        """Requests left in the current window for this key."""
        now = self._clock()
        return max(0, self.max_requests - len(self._prune(key, now)))

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)


# Shared in-memory limiters (one per process). The coordinator
# wires these into main.py — see docs/HARDENING.md.
api_limiter = RateLimiter(API_LIMIT_PER_MINUTE, 60)
write_limiter = RateLimiter(WRITE_LIMIT_PER_MINUTE, 60)
login_limiter = RateLimiter(LOGIN_MAX_FAILURES, LOGIN_WINDOW_SECONDS)


def login_key(email: str, ip: str | None) -> str:
    """Rate-limit key for login: email + IP, so one attacker IP
    cannot lock out every user, and one email cannot be tried
    from unlimited IPs without each IP counting separately."""
    return f"{email.strip().lower()}|{ip or 'unknown'}"


def check_login_allowed(store, email: str, ip: str | None) -> None:
    """Postgres-backed login check. Raises RateLimitExceeded when
    5 failures happened in the last 15 minutes for this (email, ip).
    ``store`` is any object with ``failed_attempts_since(email, ip,
    since_epoch)`` — PostgresUserStore or InMemoryUserStore."""
    since = int(time.time()) - LOGIN_WINDOW_SECONDS
    failures = store.failed_attempts_since(email, ip, since)
    if failures >= LOGIN_MAX_FAILURES:
        oldest_window_end = since + LOGIN_WINDOW_SECONDS
        raise RateLimitExceeded(max(int(oldest_window_end - time.time()), 1))


def record_login_attempt(store, email: str, ip: str | None, success: bool) -> None:
    """Persist one login attempt (success or failure)."""
    store.record_attempt(email, ip, success)


def rate_limit_dependency(limiter: RateLimiter, key_fn):
    """FastAPI dependency factory. ``key_fn(request, user)`` returns
    the limiter key (e.g. client IP, or user email for writes).

    Usage in main.py (coordinator wires it in):
        @app.post("/ingest", dependencies=[Depends(
            rate_limit_dependency(write_limiter, lambda r, u: u["email"]))])
    """
    from fastapi import Depends, HTTPException, Request

    from auth_users import require_role  # local import: keeps this module importable without FastAPI

    async def _check(request: Request, user: dict = Depends(require_role(
            "district_officer", "clinic_staff", "state_officer", "admin", "viewer"))):
        try:
            limiter.allow(key_fn(request, user))
        except RateLimitExceeded as exc:
            raise HTTPException(
                status_code=429,
                detail=f"Too many requests. Retry in {exc.retry_after} seconds.",
                headers={"Retry-After": str(exc.retry_after)},
            ) from exc
        return user

    return _check
