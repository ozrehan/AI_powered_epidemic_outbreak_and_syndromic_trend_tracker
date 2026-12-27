# MANUAL RUN — run the project without any script at all

If you do not want to run any `.ps1` / `.sh` file, run these
commands yourself, in order, in PowerShell (Windows) or a
terminal (Linux/macOS). The code is already inside the files —
nothing needs copying or pasting. Do each step once; the scripts
do exactly these same steps for you.

## What you need first (install these yourself, once)

- Python 3.11+ (tick "Add python to PATH" during install)
- Node.js 20+ (LTS)
- PostgreSQL 16 (EDB installer on Windows — tick "Add to PATH";
  on Linux, `sudo apt-get install postgresql`)
- The data file: copy `epiclim_clean.csv` into the `data/`
  folder of the unzipped project.

## 1. Make your own settings file

```powershell
Copy-Item .env.example .env
notepad .env
```
Fill in a password on the `POSTGRES_PASSWORD=` line (any random
one you make up — write it down) and a long random string on the
`JWT_SECRET=` line. Leave the SMS/email lines blank: alerts stay
in test mode, nothing is really sent.

## 2. Create the database

```powershell
psql -U postgres -h localhost -c "CREATE ROLE epidemic LOGIN PASSWORD 'the-password-you-chose';"
psql -U postgres -h localhost -c "CREATE DATABASE epidemic_tracker OWNER epidemic;"
```
`psql` asks for the "postgres" superuser password you chose when
you installed PostgreSQL.

## 3. Set up Python and load the data

```powershell
python -m venv .venv
.venv\Scripts\pip.exe install -q psycopg2-binary
.venv\Scripts\python.exe db\migrate.py --db "postgresql://epidemic:the-password-you-chose@localhost:5432/epidemic_tracker"
.venv\Scripts\python.exe db\load.py --db "postgresql://epidemic:the-password-you-chose@localhost:5432/epidemic_tracker"
```
Expect the load to say **8,984 rows / 796,427 cases**.

## 4. Install the app's packages

```powershell
.venv\Scripts\pip.exe install -q -r build\backend\requirements.txt pytest
cd build\frontend
npm install --no-audit --no-fund
cd ..\..
```

## 5. Start it (two windows)

Window 1 — backend:
```powershell
cd build\backend
..\..\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```
Window 2 — frontend:
```powershell
cd build\frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open http://127.0.0.1:5173 — the map should show the whole of
India, Kashmir to Kanyakumari. Check the backend first if it
does not: http://127.0.0.1:8000/ should say status ok.

## 6. Stop it

Close both windows (or press `Ctrl+C` in each). That is the
whole stop — nothing keeps running. See `docs/UNDO.md` for
removing everything.
