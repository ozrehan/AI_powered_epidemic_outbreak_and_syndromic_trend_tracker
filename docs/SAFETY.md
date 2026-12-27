# SAFETY — what is in this project, and what the scripts do

Written 27 Dec 2026, after the user reported that downloading and
running the zip left her system "running into a problem" and she
had to undo everything. This file is the audit result. Read it
before you run anything — it is short, and every claim in it can
be checked with the commands shown.

## There is no malware in this project

- **No .exe, no .msi, no .bat, no installer, no auto-run file.**
  Checked 27 Dec 2026 on the clean zip with
  `unzip -l iomp-project-final-clean.zip`: the archive holds only
  source code (`.py`, `.tsx`, `.ts`, `.js`, `.sql`, `.md`, `.csv`,
  `.json`, `.geojson`, `.png`, `.pdf`, `.html`, `.css`, `.yml`)
  and the setup scripts below (`.ps1`, `.sh`). A full file-type
  count is in the delivery message.
- **No file downloads or runs anything from the internet at
  runtime.** The backend and frontend only talk to each other on
  your own laptop (`127.0.0.1`). The only network calls the app
  makes are the ones you ask for (the daily IDSP check downloads
  public NCDC PDFs from the Wayback Machine).
- **No secrets in the zip.** No `.env`, no password, no API key,
  no `users.json`. The `.env.example` files contain placeholders
  only. The setup script generates a random database password
  and JWT secret and writes them into *your* `.env* on your
  laptop, never into the zip.

## What the setup scripts actually do

### `setup_native.ps1` / `setup_native.sh` (the default setup)
1. **Check** that Python 3.11+, Node 20+ and `psql`
   (PostgreSQL 16) are already installed. If any is missing it
   **stops** and tells you where to get it. It installs nothing
   itself (the Linux version used to run `sudo apt-get install
   postgresql` on its own — that was removed on 27 Dec 2026).
2. Copy `.env.example` to `.env` if missing, and generate a
   random database password + JWT secret into it (never printed).
3. Create a PostgreSQL role `epidemic` and a database
   `epidemic_tracker` on **localhost only**. It asks for the
   "postgres" superuser password you chose at install time.
4. Run the database migrations and load
   `data/epiclim_clean.csv` (8,984 rows). Idempotent — safe to
   re-run.
5. Create a Python virtual environment (`.venv`, inside the
   project folder) and install the backend packages listed in
   `build/backend/requirements.txt` into it — nothing is
   installed system-wide. Run `npm install` inside
   `build/frontend` (packages go into `build/frontend/
   node_modules`, inside the project folder).
6. **What it does NOT do:** no PATH change, no firewall rule, no
   registry change, no service, no scheduled task, no file
   outside the project folder and the PostgreSQL database, no
   download of any executable.

### `start_native.ps1` / `start_native.sh`
Start two ordinary programs, both bound to `127.0.0.1` only
(your laptop, not the network): the FastAPI backend
(`uvicorn`, port 8000) and the Vite dev server (port 5173).
Since 27 Dec 2026 the Windows version opens them in **visible
windows** and stops any previous run first, so servers can no
longer pile up invisibly and hold the ports busy. Stop with
`.\start_native.ps1 -Stop` / `Ctrl+C`, or just close the two
windows. Logs go to `logs/`.

### `setup.ps1` / `setup.sh` (Docker — OPTIONAL, do not run unless you want Docker)
Same database setup, but inside a Docker container instead of
local PostgreSQL. Since 27 Dec 2026 they refuse to run with the
old default password `changeme`; set `POSTGRES_PASSWORD` in
`.env` first. They do not install Docker — if Docker is missing
they stop.

### `scripts/backup.sh` / `scripts/restore.sh`
`pg_dump` / `pg_restore` of the `epidemic_tracker` database
only. Nothing else.

## Why the laptop may have felt "broken" before

The most likely causes, all fixed on 27 Dec 2026 (see
`docs/PROGRESS.md`):
1. **Hidden servers.** `start_native.ps1` used `-WindowStyle
   Hidden`: the servers kept running invisibly after PowerShell
   closed, ports 8000/5173 stayed busy, and the next start
   failed with "address already in use". There was nothing
   visible to stop. Fixed: visible windows + stop-previous-run.
2. **A long, heavy first setup.** `pip install` builds Prophet
   (CmdStan) and `npm install` downloads hundreds of packages —
   the laptop can feel slow for several minutes on the first
   run. That is normal, not damage; it finishes, and later runs
   are fast. `docs/MANUAL-RUN.md` shows how to run each step
   by hand if you would rather not run a script at all.
3. **The Windows Firewall prompt.** The first time a server
   starts, Windows may ask whether to allow Python/Node through
   the firewall. The app only needs localhost, so you can
   decline / untick public networks — it still works.
4. **The old Docker setup's `changeme` password** and the old
   `build/database.zip` (Day-3 pack) — both removed.

## How to check all of this yourself

```powershell
# Windows PowerShell, in the unzipped folder:
# 1. No executables in the project:
Get-ChildItem -Recurse -Include *.exe,*.msi,*.bat | Select-Object FullName
# 2. What the setup script does — it is plain text, read it:
notepad .\setup_native.ps1
# 3. What is listening on the app ports (only after you start it):
netstat -ano | findstr ":8000 :5173"
```

## Undo

See `docs/UNDO.md` — stop, delete the folder, drop the database,
uninstall PostgreSQL if you installed it only for this project.
