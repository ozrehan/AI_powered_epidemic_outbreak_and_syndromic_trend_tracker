# Login + roles — setup guide

Login is Limit 4 of the tracker: until now anyone who could reach the
server could call `POST /ingest` or `POST /alerts/check`. `auth.py`
adds JWT login and five roles. `main.py` wires it in with one call
(see "Wiring it in").

## Libraries used (exact)

| Piece | Library | Version tested |
|---|---|---|
| JWT | **PyJWT** (`import jwt`) | 2.10.1 |
| Password hashing | **bcrypt, used directly** (`import bcrypt`, `gensalt(rounds=12)`) | 4.1.3 |
| Password fallback | stdlib `hashlib.pbkdf2_hmac` (sha256, 600,000 iterations) | — |
| Web framework | FastAPI (already in `requirements.txt`) | 0.115.6 in the test venv |

Why not python-jose: unmaintained; PyJWT is the maintained equivalent
and was verified in the sandbox. Why not passlib: passlib 1.7.4 is
broken with bcrypt >= 4.1 (it reads `bcrypt.__about__`, which no
longer exists), so `auth.py` calls bcrypt directly and falls back to
stdlib pbkdf2 when bcrypt is missing. Hashes are tagged by scheme
(`$2b$...` for bcrypt, `pbkdf2$...` for the fallback) so a hash made
by either scheme still verifies.

Install: `pip install -r requirements.txt` (PyJWT, twilio and bcrypt
are appended there in the SMS + auth section).

## How to run login

1. Copy the template and set the secret (no default exists):
   ```
   cd build/backend
   cp .env.example .env
   # in .env, set JWT_SECRET to a long random string (at least 32 chars):
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
   Login refuses to issue tokens without `JWT_SECRET` — that is
   deliberate. A deployment that forgot its secret must fail loudly,
   not sign tokens with a key everyone knows.
2. Create the first admin account. There are NO demo accounts
   and NO demo passwords in this project — the first admin is
   created by hand, once, from a shell, with the password passed
   in an environment variable (never typed into a file or printed):
   ```
   python -c "import os; from auth import UserStore; UserStore().add_user(os.environ['ADMIN_USER'], os.environ['ADMIN_PASSWORD'], 'admin')"
   ```
   with `ADMIN_USER` and `ADMIN_PASSWORD` set in that shell first
   (password at least 8 characters; use a long random one). This
   creates `build/backend/users.json` (git-ignored, hashes only).
   Every later account is created by that admin through
   `POST /auth/register` — there is no public self-signup.
3. Start the server (after the integrator wires the routes in):
   ```
   uvicorn main:app --reload
   ```
4. Log in (with the admin account you just created, or any
   account an admin made for you):
   ```
   curl -X POST http://127.0.0.1:8000/auth/login \
     -H "Content-Type: application/json" \
     -d '{"username": "<your username>", "password": "<your password>"}'
   ```
   Reply: `{"access_token": "eyJ...", "token_type": "bearer",
   "username": "<your username>", "role": "admin"}`.
   Use it as `Authorization: Bearer eyJ...` on later calls.
5. Check who you are: `GET /auth/me` with the Bearer token.

No demo logins exist. If you cannot log in, ask your admin for
an account — do not look for a demo password, there is not one.

## Role table

| Permission | viewer | district_officer | state_officer | hospital_admin | admin |
|---|---|---|---|---|---|
| Read everything (GET) | yes | yes | yes | yes | yes |
| Acknowledge alerts (`alerts:acknowledge`) | no | own district only | own state only | own hospital/district | any |
| Run alert check (`alerts:check`) | no | no | no | no | yes |
| Ingest new data (`ingest`) | no | no | no | no | yes |
| Write lab results (`lab-results:write`) | no | no | no | no | yes |
| Manage users (`users:manage`) | no | no | no | no | yes |

"Own district/state" is the scope check in `auth.can_acknowledge_alert`:
an admin can acknowledge any alert; an officer only alerts in their
own state (district officers also only their own district); a viewer
cannot acknowledge at all. The scope fields (`state`, `district`)
travel inside the JWT, so the endpoint can check them without another
database read.

## Wiring it in (for the integrator)

In `main.py`, once, near the top after `app = FastAPI(...)`:

```python
from auth import register_auth_routes
register_auth_routes(app)   # adds POST /auth/login, POST /auth/register, GET /auth/me
```

Then guard the write endpoints — a viewer calling one must get 403:

```python
from fastapi import Depends
from auth import require_permission

@app.post("/ingest")
async def ingest(file: UploadFile = File(...),
                 user=Depends(require_permission("ingest"))):
    ...

@app.post("/alerts/check")
def check_alert(..., user=Depends(require_permission("alerts:check"))):
    ...
```

`POST /auth/register` is already admin-only inside `auth.py`
(it requires `users:manage`). There is NO public self-signup: new
officers are created by an admin, never by themselves.

## What is still NOT production-grade

- **No demo accounts ship with the project.** The only accounts
  are the ones an admin creates (first admin by hand, the rest
  via `POST /auth/register`). Never create a shared or
  well-known-password account for testing and leave it in place.
- **No password reset.** There is no forgot-password / reset flow.
  A locked-out user today needs an admin to re-create the account.
- **No HTTPS enforcement in dev.** `uvicorn --reload` serves plain
  HTTP on localhost, which is fine for a laptop demo. A real
  deployment must run behind HTTPS (tokens in plain HTTP can be
  stolen on a network) — use a reverse proxy with TLS.
- **JWT secret must come from `.env` (`JWT_SECRET`).** There is no
  default and no hard-coded secret. If `.env` is lost, all tokens
  stop working and everyone must log in again — that is the safe
  failure mode.
- **Token expiry is 8 hours** (`JWT_EXPIRE_MINUTES`, default 480).
  There is no refresh-token flow and no server-side logout /
  revocation list — a stolen token works until it expires. Keep the
  8-hour window short and do not lengthen it without a reason.
- **Users live in a JSON file** (`users.json`), not in Postgres.
  That is a deliberate stand-in: move the store to the Day 3
  Postgres `users` table (with the same bcrypt hashes) before any
  real deployment, and keep `users.json` git-ignored.
- **No rate limiting or lockout** on `/auth/login` — a brute-force
  attacker can keep guessing. Add rate limiting (e.g. slowapi) and
  account lockout before exposing the server beyond localhost.
- **No audit log** of logins / failed logins / role changes yet.

## Testing (standalone — no server needed)

```
cd build/backend
python auth.py            # hash/verify, JWT issue/verify, role checks
```

Expected from `python auth.py`: hash scheme `bcrypt`, right password
verifies `True`, wrong password `False`, a decodable token for
`smoke-viewer` (a throwaway test account in a temp file, random
password, never printed), viewer denied `ingest`, admin allowed
`ingest`, district officer allowed only own-state alerts.

## Still missing for real deployment

- `main.py` wiring (the two snippets above) + the 403 route test.
- Postgres `users` table replacing `users.json`.
- Password reset flow, HTTPS, rate limiting / lockout, login audit log.
- Real accounts for every officer, created by an admin (the first
  admin is bootstrapped by hand — see "How to run login").
- Frontend login screen + storing the token (currently the React
  dashboard has no login page — `App.tsx` calls the APIs directly).
