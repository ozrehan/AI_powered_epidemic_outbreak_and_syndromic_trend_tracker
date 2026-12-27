# UNDO — how to stop the project and remove everything it created

Nothing in this project is hidden, nothing runs at startup, and
nothing is installed system-wide by the project scripts (see
`docs/SAFETY.md`). If anything feels wrong, undo it in this order.
Every step below is safe to run even if the app was never started.

## 1. Stop the app (30 seconds)

**Windows (PowerShell, in the project folder):**
```powershell
.\start_native.ps1 -Stop
```
or the same thing:
```powershell
.\stop_native.ps1
```
Then close the two server windows if they are still open (one says
uvicorn/backend, one says Vite/frontend). Check it worked: open
http://127.0.0.1:5173 — it should now say "can't reach this page".
That means the app is stopped, not broken.

**Linux / macOS:**
```bash
./stop_native.sh
# or: press Ctrl+C in the terminal where you ran ./start_native.sh
```

If a port is still busy afterwards (you see "address already in
use" on the next start), find what is listening and stop it:
- Windows: `netstat -ano | findstr :5173` then
  `taskkill /PID <the number> /F` — only for the number that
  `netstat` showed on port 5173 or 8000.
- Linux/macOS: `lsof -i :5173` then `kill <the number>`.

## 2. Remove the project folder

Delete the unzipped folder (e.g. `iomp-project-final-clean`).
That removes all the code, the Python virtual environment
(`.venv`), the frontend packages (`build/frontend/node_modules`),
the logs (`logs/`), and the `.env` file with your generated
passwords. Nothing else on your laptop is touched by deleting
this folder.

## 3. Remove the database (optional — only if you want the data gone)

The app's data lives in PostgreSQL, in a database called
`epidemic_tracker`, owned by a role called `epidemic`. Removing
the folder in step 2 does NOT remove the database. To remove it:

**Windows (PowerShell):**
```powershell
psql -U postgres -h localhost -c "DROP DATABASE epidemic_tracker;"
psql -U postgres -h localhost -c "DROP ROLE epidemic;"
```
`psql` will ask for the "postgres" superuser password you chose
when you installed PostgreSQL.

**Linux / macOS:**
```bash
sudo -u postgres psql -c "DROP DATABASE epidemic_tracker;"
sudo -u postgres psql -c "DROP ROLE epidemic;"
```

Check it is gone: `psql -U postgres -h localhost -l` should no
longer list `epidemic_tracker`.

## 4. Uninstall PostgreSQL (optional — only if you installed it just for this project)

Only do this if you do not use PostgreSQL for anything else.

**Windows:** Settings → Apps → installed apps → find
"PostgreSQL 16" → Uninstall. Then, if you want, delete the data
folder `C:\Program Files\PostgreSQL\16\data` (the uninstaller
asks about this). Nothing else is removed.

**Linux (Debian/Ubuntu):**
```bash
sudo apt-get remove --purge postgresql postgresql-16
sudo rm -rf /etc/postgresql /var/lib/postgresql
```

## 5. Uninstall Python / Node.js (optional — only if you installed them just for this project)

Only do this if you do not use them for anything else.
Windows: Settings → Apps → uninstall "Python 3.11" and
"Node.js". The project never changes Python or Node themselves;
it only installs packages *inside its own folder* (`.venv`,
`node_modules` — deleted in step 2).

## What the project NEVER changed (so there is nothing to undo)

- No program starts when Windows starts. No scheduled task, no
  service was created by the project (PostgreSQL itself runs as
  a Windows service only because *you* installed it — see step 4).
- No firewall rule, no PATH change, no registry change, no file
  outside the project folder and the PostgreSQL database.
- No account, password or setting on any website was changed.
- The project never sent a real SMS or email (test mode only)
  and never uploaded anything anywhere.

## If something still looks wrong after these steps

Tell Muse exactly what you see (a screenshot and the last lines
of `logs\backend-native.log` / `logs\frontend-native.log`), and
which step above you were on. Do not delete anything else, and
do not run any "cleaner" tool — the steps above are the whole
undo.
