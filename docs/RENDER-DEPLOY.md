# Deploy the backend (and frontend) to Render

The backend currently runs on your laptop / in this sandbox. This
guide moves it to Render so anyone with the link can open it — no
laptop, no local Postgres. **Nothing here is deployed yet**: this
file only prepares the config. The deploy itself needs your Render
account and your GitHub repo, which Muse cannot do for you.

## What Render runs

| Piece | Render service | Plan in `render.yaml` |
|---|---|---|
| FastAPI backend | Web Service `epidemic-backend` (Docker, slim image) | free (512 MB RAM, sleeps after inactivity) |
| React frontend | Static Site `epidemic-frontend` | free |
| PostgreSQL 16 | `epidemic-db` | free (1 GB, **expires after 90 days**) |

Costs to know before you start: the free Postgres expires after
90 days — after that you need the paid Starter database (check
render.com/pricing on the day; it was about $6/month). The free web
service sleeps when nobody uses it, so the first request after a
while takes ~50 seconds to wake up. The forecast is precomputed
offline (see below) — the backend never trains on Render, so the
risk map works on the free 512 MB service.

What the slim Render image leaves out, honestly: Prophet, XGBoost,
SHAP and Twilio are NOT installed on Render (see
`build/backend/requirements-render.txt`). The product still works:
the forecast is the gradient-boosting model (`/forecast2`), alerts,
clinic reports, beds, IDSP events and login all work. What changes:
legacy `GET /forecast` (Prophet) answers 503 "Prophet is not
installed"; the XGBoost second opinion is unavailable; SMS stays in
mock/test mode. If you need Prophet on Render, use
`build/Dockerfile.backend` instead and a paid plan.

## The forecast is precomputed, never trained on Render

27 Dec 2026 fix: the full v1 training peaks at 1,031 MB RSS
(1,262,588-row feature frame, 687 MB, plus a 300-iteration HGB
fit), over twice the free tier's 512 MB — every risk-map call was
OOM-killed (502) and the map stayed grey. So the training is done
offline, once, by `python3 scripts/precompute_forecast.py`, and
the exact probabilities + reasons ship in the repo as
`build/backend/data/forecast_hgb_v1.json` (1,796 pairs, as of
2022-06-13, top forecast Morena ADD 0.1923). The backend serves
that file in milliseconds and never trains on a request. If the
case data ever changes (newer as_of, e.g. after an IHIP export),
re-run the script, commit the new JSON, and redeploy; until then
the backend serves the old file labelled stale instead of
crashing. A lighter re-training was measured (every-4th-week
origins, 150 iterations: 397 MB) but its probabilities differ
sharply from the full model (max 0.33 vs 0.19), so it is NOT used.
Full numbers: `docs/RISK-MAP-OOM-FIX.md`.

## Step 1 — Push the repo to GitHub (5 minutes)

Render deploys from GitHub, so the code must be there first.

1. Go to https://github.com/vaishnavi861/AI_powered_epidemic_outbreak_and_syndromic_trend_tracker
   (the repo already exists; the remote is set in the local repo).
2. Push from your laptop (or ask Muse to push once you choose how
   to sign in — GitHub login, or a personal access token through
   the secure vault). The push must include `render.yaml`,
   `build/Dockerfile.backend-render`,
   `build/backend/requirements-render.txt`,
   `scripts/clean_epiclim.py` and the CORS change in
   `build/backend/main.py` (27 Dec 2026).
3. Check on GitHub that `render.yaml` is at the repo root.

## Step 2 — Create a Render account and deploy the Blueprint

1. Go to https://render.com and sign up (or sign in) — free, use
   your GitHub account to sign in, it makes step 3 one click.
2. Dashboard -> **New +** -> **Blueprint** -> **Connect** your
   GitHub account and pick the repo
   `AI_powered_epidemic_outbreak_and_syndromic_trend_tracker`.
3. Render reads `render.yaml` and shows three things to create:
   `epidemic-backend` (Web Service), `epidemic-frontend`
   (Static Site), `epidemic-db` (PostgreSQL). Leave the plans as
   shown (free). Click **Apply**.
4. Wait for the build. The backend Docker build takes several
   minutes (pandas + scikit-learn). If it fails, open the deploy
   log and send the last lines to Muse — do not retry blindly.
5. When it finishes, Render shows the backend URL, something like
   `https://epidemic-backend-xxxx.onrender.com`. Copy it.
   Check it in your browser: `https://<your-backend>/` — expect
   `{"status": "ok", ...}` or a 503 saying Postgres is down if the
   database is not ready yet. **The database is empty at this
   point — the next step fills it.**

## Step 3 — Load the data into the Render database

The data CSV is NOT in Git (it never is), so it is not on Render.
Rebuild it there from the public Zenodo original, in a Render Shell:

1. In the Render Dashboard, open the `epidemic-backend` service ->
   **Shell** (top right).
2. In the shell, run:
   ```bash
   curl -L -o /tmp/Final_data.csv "https://zenodo.org/records/14580510/files/Final_data.csv?download=1"
   python scripts/clean_epiclim.py /tmp/Final_data.csv data/epiclim_clean.csv
   ```
   Expect: `rows: 8984, dropped bad-case rows: 1, total cases:
   796427`. The MD5 note is expected (see
   `scripts/clean_epiclim.py` — Temp formatting differs on 116
   rows by under 1e-6 K; the values are identical).
3. Then run the migrations and the load (DATABASE_URL is already
   set in the Shell from the Blueprint):
   ```bash
   python db/migrate.py
   python db/load.py --accept-new-version
   ```
   Expect: `Loaded: 8984 rows`. If `db/load.py` complains the
   MD5 is not approved, that is why `--accept-new-version` is
   there — it is the documented flag for a rebuilt file.
4. Create your admin account in the same Shell:
   ```bash
   python scripts/create_admin.py --email you@health.gov.in --name "Your Name"
   ```
   It prompts for a password. This is the ONLY admin — there are
   no demo accounts.
5. Check the backend again: `https://<your-backend>/trend?state=Maharashtra&disease=Dengue&weeks=1`
   Expect total **10548**. If it says "No data", the load in
   step 3 did not run — check its output.

## Step 4 — Connect the frontend to the backend (two URLs)

The frontend and backend are separate Render services, so each
needs the other's URL. Do them in this order:

1. In the Dashboard, open `epidemic-frontend` -> **Environment**,
   set `VITE_API_URL` to your backend URL from step 2, e.g.
   `https://epidemic-backend-xxxx.onrender.com` (no trailing
   slash, no `/api` — the frontend adds that). Save, then
   **Manual Deploy -> Deploy latest commit** — a static site
   bakes this value in at build time, so changing it without a
   redeploy does nothing.
2. Open `epidemic-backend` -> **Environment**, set `CORS_ORIGINS`
   to your frontend URL, e.g.
   `https://epidemic-frontend-xxxx.onrender.com`. Save — the
   backend redeploys itself. Without this the browser blocks
   every frontend call (CORS error in the console, "No data"
   on every screen).
3. Open the frontend URL in your browser and sign in with the
   admin from step 3. The home map should load with real risk
   colours for week 13 Jun 2022. If every screen says "No data"
   and the browser console says CORS, step 4.2 is the problem —
   check the exact frontend URL matches, character for character.

## Step 5 — What stays in test mode

SMS and email are still in test mode on Render (`SMS_TEST_MODE=true`,
`EMAIL_TEST_MODE=true` in `render.yaml`). Nothing is really sent.
To send real alerts you still need the MSG91 account + DLT approval
and the Gmail App Password — see `docs/NEEDS_FROM_ME.md`. Set them
as environment variables on the backend service and set both test
modes to `false` only after a test alert to your own phone/inbox.

## Local dev is unchanged

On your laptop, nothing changes: `./setup_native.sh` /
`.\setup_native.ps1` and `npm run dev` still use the Vite `/api`
proxy to localhost:8000, and `VITE_API_URL` stays unset. CORS
allows localhost:5173 always.

## If the deploy fails

Send Muse the service name (`epidemic-backend` /
`epidemic-frontend` / `epidemic-db`), the step number above, and
the last 20 lines of the deploy log. The most likely failures:
- Backend build out of memory on free tier -> upgrade to Starter.
- `GET /` returns 503 -> database not ready or migrations not
  run (step 3).
- Frontend shows "No data" everywhere -> `VITE_API_URL` not set
  or not redeployed (step 4.1), or `CORS_ORIGINS` wrong (4.2).
- Risk map grey with "Risk colours not available" -> the
  precomputed forecast file is missing from the deployed image;
  check `build/backend/data/forecast_hgb_v1.json` is in the repo
  and the deploy log shows it copied.

## Not verified (do not claim otherwise)

- **Render is NOT deployed.** No Render account, no push and no
  deploy have happened — this file and `render.yaml` are prepared
  config only. The Docker build was NOT run (no Docker in this
  sandbox), and `render.yaml` was validated as YAML only.
- The Zenodo download URL in step 3 was not fetched live here;
  if it 404s, download `Final_data.csv` from
  https://doi.org/10.5281/zenodo.14580510 by hand and use the
  Shell's file upload instead.
- Free-tier prices and expiry (90 days) are Render's published
  terms as of Dec 2026 — check render.com/pricing before you
  commit to them.
