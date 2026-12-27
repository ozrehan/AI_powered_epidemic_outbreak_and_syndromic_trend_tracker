# Deployment guide — epidemic tracker (Stage 6)

Pilot deployment for a district/state health office. One server,
Postgres + FastAPI backend + React frontend, behind HTTPS.

> **Honest status (25 Dec 2026):** this guide is documentation.
> HTTPS is **not configured** — only a sample Caddyfile is provided
> below; nobody has pointed a domain at a server yet, and no
> production run has happened. Backups, auth and logging code are
> written and unit-tested in the sandbox. The **native (no-Docker)
> path below was run live in the sandbox on 25 Dec 2026** (local
> Postgres 16, migrate + 8,984-row load, backend + frontend
> started, 25/25 end-to-end test — see `docs/PROGRESS.md`).
> The **Docker path was never run live** (no Docker in the sandbox).
> Do not call this production until the checklist at the end
> has been ticked on the real server.

## 1. One-command setup — native first (no Docker, default)

The laptop setup needs no Docker at all. Local Postgres 16 +
Python venv + `npm run dev`:

```bash
# Linux / macOS (repo root)
./setup_native.sh    # checks tools, creates .env + role/database,
                     # migrates, loads 8,984 rows, installs deps
./start_native.sh    # backend on :8000, dashboard on :5173
```

```powershell
# Windows PowerShell (repo root)
.\setup_native.ps1
.\start_native.ps1
```

Then open http://127.0.0.1:5173. Stop with Ctrl+C (Linux) or
`.\start_native.ps1 -Stop` (Windows). What `.env` you have to
fill in yourself: only the SMS/email lines — see
`docs/NEEDS_FROM_ME.md`. Check what is still missing any time with:

```bash
python3 scripts/check_env.py   # never prints a secret value
```

Docker (optional — same product, containers instead of local Postgres):

```bash
git clone <repo-url> epidemic-tracker && cd epidemic-tracker
cp .env.example .env        # then fill in every secret (see §3)
python db/migrate.py        # applies db/migrations/001–008
python scripts/create_admin.py --email you@health.gov.in --name "Your Name"
docker compose up --build -d   # backend + frontend + Postgres
curl http://localhost:8000/    # health check (see §6)
```

Without Docker and without the native scripts, run the backend by hand:
`pip install -r build/backend/requirements.txt` then
`uvicorn main:app --host 0.0.0.0 --port 8000` from `build/backend/`,
and build the frontend with `npm run build` in `build/frontend/`
and serve `dist/` from the reverse proxy.

## 2. Installing PostgreSQL 16 (native path only)

Docker users skip this section — the `db` container is Postgres.

### Windows — EDB installer (the normal way on the laptop)

1. Go to https://www.enterprisedb.com/downloads/postgres-postgresql-downloads
   and download **PostgreSQL 16** for Windows x86-64.
2. Run the installer. Keep the defaults (port **5432**, locale default).
   When it asks for a password for the `postgres` superuser, choose
   one and **write it down** — you need it every time a setup script
   creates a database (it is the only password you type by hand).
3. On the "Select Components" screen keep all four ticked. On the
   last screen, **untick "Launch Stack Builder"** — it is not needed.
4. After install, tick "Add to PATH" if the installer offers it; if
   not, add `C:\Program Files\PostgreSQL\16\bin` to PATH yourself:
   Start menu → "Edit the system environment variables" →
   Environment Variables → Path → Edit → New → paste the folder → OK.
   Close and reopen PowerShell afterwards.
5. Check it worked: open a new PowerShell and run `psql --version`
   (expect `psql (PostgreSQL) 16.x`) and
   `pg_isready -h localhost` (expect `accepting connections` — the
   service starts automatically; if not, open Services with
   `services.msc`, find `postgresql-x64-16`, and Start it).
6. Then run `.\setup_native.ps1` — it will ask for the `postgres`
   password you chose in step 2 when it creates the app role/database.

### Linux — apt (Debian / Ubuntu)

```bash
sudo apt-get update
sudo apt-get install -y postgresql   # installs PostgreSQL 16 on Ubuntu 24.04
sudo pg_lsclusters                   # expect: 16 main 5432 online
```

If the cluster is not online: `sudo pg_ctlcluster 16 main start`.
`./setup_native.sh` does this start for you if it can, and installs
PostgreSQL itself with apt when `psql` is missing and passwordless
sudo is available. No TimescaleDB is needed: the migration leaves
`disease_reports` a plain table when the extension is absent, and
the load works the same (verified live in the sandbox, 8,984 rows).

### macOS — Homebrew (if ever needed)

```bash
brew install postgresql@16
brew services start postgresql@16
```


## 3. Environment variables (every one — all required unless noted)

The full list, grouped and commented in plain language, is in
`.env.example` (repo root) and `build/backend/.env.example`.
`scripts/check_env.py` reports what is set / missing / still in
test mode without printing any secret value.

| Variable | What it is | How to get it |
|---|---|---|
| `DATABASE_URL` | Postgres connection string | `postgresql://epidemic:***@localhost:5432/epidemic_tracker` — created by `setup_native` (see §2); on Docker, the `db` service |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` / `POSTGRES_PORT` | The four parts `DATABASE_URL` is built from | `setup_native` generates the password + `JWT_SECRET` when blank; never use `changeme` beyond a laptop nobody else can reach |
| `JWT_SECRET` | Signs login tokens; **no default — the backend refuses to start without it** | `python -c "import secrets; print(secrets.token_hex(32))"` — min 32 chars in production |
| `JWT_EXPIRE_MINUTES` | Token lifetime (optional, default 480 = one shift) | number, e.g. `480` |
| `EPIDEMIC_ENV` | `development` or `production` (optional, default unset) | set `production` on the real server — it turns on the JWT length check and the extra restore confirmation |
| `PHONE_ENCRYPTION_KEY` | Fernet key encrypting phone numbers (optional — without it, phone numbers are stored as NULL, never plaintext) | `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `LOG_LEVEL` | `INFO` / `WARNING` / `ERROR` (optional, default `INFO`) | — |
| `LOG_FILE` | Error/JSON log path (optional, default `logs/app.log`; empty = stderr only) | — |
| `BACKUP_DIR` | Where `backup.sh` writes dumps (optional, default `<repo>/backups`) | — |
| `RETENTION_DAYS` | Backup retention (optional, default `7`) | — |
| `SMS_PROVIDER` | `msg91` (default), `twilio`, or `mock` | — |
| `SMS_TEST_MODE` / `EMAIL_TEST_MODE` | `true` = nothing sent, logged only (default, safe); `false` = live, only when credentials are present | — |
| `MSG91_AUTH_KEY`, `SMS_SENDER_ID`, `MSG91_TEMPLATE_ID_WARNING`, `MSG91_TEMPLATE_ID_URGENT` | MSG91 account + DLT sender/template ids | MSG91 console / DLT portal (see `docs/NEEDS_FROM_ME.md` §6) |
| `TWILIO_*` | SMS alerts via Twilio instead of MSG91 — see `build/backend/SMS-SETUP.md` (optional, pilot only) | Twilio console |
| `ALERT_SMS_RECIPIENTS` | Phone numbers that get alert SMSes | comma-separated E.164, e.g. `+919876543210` |
| `SMS_DAILY_CAP_RS` / `SMS_MAX_PER_RECIPIENT_PER_DAY` / `SMS_PAUSED` | SMS safety limits (defaults Rs 500/day, 5/day/recipient, not paused) | — |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_USE_TLS` | Email alerts via SMTP (Gmail: `smtp.gmail.com:587`, App Password, not the normal password) | Google Account → Security → App passwords |
| `ALERT_EMAIL_FROM` | Address alert mail comes from (defaults to `SMTP_USER`) | — |
| `ALERT_EMAIL_TO` | Addresses that get alert emails | comma-separated |
| `ALERT_ESCALATION_HOURS` | Hours before an Urgent alert escalates (default 2) | — |

Never commit `.env`. Never put a secret on a command line where
shell history can see it. Rotate `JWT_SECRET` by setting a new one
and restarting — all existing tokens stop working immediately.

## 4. Database

* Postgres 16 (see `db/README.md`). TimescaleDB is **optional**:
  with Docker you get it in the `db` image; natively, plain
  Postgres works — migration 001 leaves `disease_reports` a plain
  table when the extension is absent, and the load is identical
  (verified live, 8,984 rows). Apply migrations with
  `python db/migrate.py` — it records each version in
  `schema_migrations` and re-running is a no-op.
* **Least-privilege DB user:** the app role gets SELECT/INSERT/UPDATE
  on the app tables only — no DROP, no DELETE on `audit_log`
  (append-only by convention). Run migrations as a separate admin role.
* No demo accounts exist anywhere. The `users` table starts empty;
  the first admin is created only by `scripts/create_admin.py`,
  which prompts for the password and refuses to run once any user exists.

## 5. HTTPS (reverse proxy) — sample config, NOT yet configured

Point a domain at the server, then use Caddy (automatic HTTPS) in
front of the backend (port 8000) and the frontend build. Save as
`Caddyfile` on the server and run `caddy run`:

```caddy
tracker.example.in {
    reverse_proxy /api/* localhost:8000
    reverse_proxy localhost:8000
    # Frontend: serve the built files instead of proxying, if you
    # built it separately:
    # root * /srv/epidemic-tracker/build/frontend/dist
    # file_server
    header Strict-Transport-Security "max-age=31536000"
}
```

Or nginx (you must obtain the certificate yourself, e.g. certbot):

```nginx
server {
    listen 443 ssl;
    server_name tracker.example.in;
    ssl_certificate /etc/letsencrypt/live/tracker.example.in/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/tracker.example.in/privkey.pem;
    location / { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $host; }
}
```

Until a domain + certificate exist, the app is HTTP-only on a
private network. **Do not expose it to the public internet over HTTP.**

## 6. Health check

* Current: `GET /` returns `{"project": ..., "status": "ok",
  "database_mode": "postgres", ...}` and **503 when Postgres is down**.
* `GET /health` does **not** exist yet in `main.py`. The coordinator
  adds it from the router snippet in `docs/HARDENING.md` (§5).
  Contract once added: `200 {"status": "ok", "database": "up"}`,
  `503 {"status": "degraded", "database": "down"}`. Not rate-limited,
  no auth — monitoring must be able to poll it freely.
* Smoke test after deploy: `curl -f http://localhost:8000/` must
  return 200; `curl -f http://localhost:8000/health` must return
  200 after the snippet is wired in.

## 7. Backups

```bash
scripts/backup.sh            # pg_dump -> backups/epidemic-tracker-<ts>.sql.gz, keeps 7 days
scripts/restore.sh backups/epidemic-tracker-<ts>.sql.gz   # asks for RESTORE; --force skips the prompt
```

Run `backup.sh` from cron daily (e.g. `0 2 * * * /path/to/scripts/backup.sh`)
and check its exit code. **Test a restore on a spare database at
least once before the pilot goes live** — an untested backup is not
a backup. Restore is destructive: it drops and recreates the
database. See `docs/HARDENING.md` §6 for the full contract.

## 7a. Daily IDSP check (automatic weekly-outbreak fetch)

`scripts/check_idsp_daily.py` fetches any new NCDC weekly outbreak
PDFs, parses them and imports the outbreak-event rows into
`idsp_rows`. It needs only Python and `DATABASE_URL` in `.env` — no
manual downloading. Weeks already in the database are skipped, and a
run with nothing new exits 0. Full method, failures and live results:
`docs/IDSP-BACKFILL.md`; fetcher: `scripts/idsp_auto_fetch.py`.

Linux cron (daily 07:00):

```
0 7 * * * cd /path/to/iomp-project && python scripts/check_idsp_daily.py >> logs/idsp_daily.log 2>&1
```

Windows Task Scheduler (native setup, daily 07:00) — create a basic
task with Program `python`, Arguments `scripts\check_idsp_daily.py`,
Start in `C:\path\to\iomp-project`. Run it once by hand first and
check `data/idsp_auto_fetch_state.json` for the run summary.

Notes: the fetcher downloads from Wayback Machine snapshots of the
public NCDC PDFs (the NCDC site itself returns 403 to automated
requests); the original NCDC URL is recorded as `source_url`. NCDC
publishes with a ~9-week lag, so expect new weeks roughly weekly, not
daily. IDSP rows are outbreak *events* — they never feed the forecast.

## 8. Logging and monitoring

* Structured JSON logs: stderr + rotating file `logs/app.log`
  (5 MB × 5). See `build/backend/logging_config.py`.
* Passwords, tokens and phone numbers are redacted before any line
  is written — grep the log for a password and you should find nothing.
* Audit trail: the `audit_log` table records every login, failed
  login, user creation and (once wired in) alert acknowledgement.
* Monitoring minimum for the pilot: poll `GET /health` every minute
  and alert when it is not 200; watch disk space on the backup
  directory; check `logs/app.log` for `level: "ERROR"` daily.

## 9. Go-live checklist (tick on the real server, not here)

- [ ] `.env` filled in, `JWT_SECRET` ≥ 32 chars, `EPIDEMIC_ENV=production`
- [ ] Migrations 001–008 applied to live Postgres
- [ ] First admin created via `create_admin.py`; login works; wrong password ×5 locks out for 15 min
- [ ] `GET /health` returns 200 (after coordinator wires it in)
- [ ] HTTPS live (Caddy or nginx + valid certificate), HTTP redirects to HTTPS
- [ ] `backup.sh` run once by hand; a restore tested on a spare DB
- [ ] Frontend production build served; login page reachable over HTTPS
- [ ] One district officer + one clinic staff account created by the admin, with correct district scope
