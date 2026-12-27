# Native (no-Docker) setup for the epidemic tracker — Windows PowerShell.
# Usage (repo root, in PowerShell):  .\setup_native.ps1
#
# This is the DEFAULT setup for the laptop. Docker is optional now —
# see docker-compose.yml if you prefer containers.
#
# What it does:
#   1. Checks Python 3.11+, Node 20+, and a local PostgreSQL 16
#      (EDB installer, NOT Docker — see docs/DEPLOYMENT.md section 2).
#   2. Creates .env from .env.example if missing, and fills in a
#      random POSTGRES_PASSWORD and JWT_SECRET if those lines are
#      blank (never printed).
#   3. Creates the Postgres role + database if missing. psql will ask
#      for the "postgres" superuser password you chose during install.
#   4. Runs db\migrate.py, then db\load.py on data\epiclim_clean.csv
#      (expect 8,984 rows / 796,427 cases).
#   5. Creates .venv, installs the backend requirements, and runs
#      `npm install` for the frontend.
# Safe to re-run: migrations and the load are idempotent.
# Then start everything with:  .\start_native.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Fail($msg) { Write-Error $msg; exit 1 }

# --- 0. .env ---------------------------------------------------------------
if (-not (Test-Path .env)) {
  if (-not (Test-Path .env.example)) { Fail ".env.example is missing — are you in the repo root?" }
  Copy-Item .env.example .env
  Write-Host "Created .env from .env.example — fill in the SMS/email lines later (see docs\NEEDS_FROM_ME.md)."
}
# Fill in a random database password + JWT secret if those lines are
# blank. Values are written to .env only, never printed.
python -c @'
import re, secrets
from pathlib import Path
p = Path(".env")
text = p.read_text(encoding="utf-8")
def fill(key, value):
    global text
    m = re.search(rf"(?m)^{key}=\s*$", text)
    if m:
        text = text[:m.start()] + f"{key}={value}" + text[m.end():]
        return True
    if not re.search(rf"(?m)^{key}=", text):
        text += f"\n{key}={value}\n"
        return True
    return False
changed = []
if fill("POSTGRES_PASSWORD", secrets.token_hex(16)):
    changed.append("POSTGRES_PASSWORD (generated)")
if fill("JWT_SECRET", secrets.token_hex(32)):
    changed.append("JWT_SECRET (generated)")
if changed:
    p.write_text(text, encoding="utf-8")
    print("Generated and saved to .env (not shown here): " + ", ".join(changed))
'@
if ($LASTEXITCODE -ne 0) { Fail "Could not update .env (is Python installed?). Run: python --version" }

# Load .env into the environment (only keys not already set).
Get-Content .env | ForEach-Object {
  $line = $_.Trim()
  if ($line -and -not $line.StartsWith('#') -and $line.Contains('=')) {
    $key, $value = $line.Split('=', 2)
    $key = $key.Trim(); $value = $value.Trim().Trim("'", '"')
    if ($key -and -not (Test-Path "env:$key")) {
      # Expand ${OTHER} from values already loaded (DATABASE_URL uses it).
      while ($value -match '\$\{([^}]+)\}') {
        $varName = $Matches[1]
        $varValue = if (Test-Path "env:$varName") { (Get-Item "env:$varName").Value } else { "" }
        $value = $value.Replace('${' + $varName + '}', $varValue)
      }
      Set-Item -Path "env:$key" -Value $value
    }
  }
}

$pgUser = if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "epidemic" }
$pgDb = if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "epidemic_tracker" }
$pgPort = if ($env:POSTGRES_PORT) { $env:POSTGRES_PORT } else { "5432" }
$pgPass = $env:POSTGRES_PASSWORD
if (-not $pgPass) { Fail "POSTGRES_PASSWORD is empty in .env and could not be generated. Set it by hand." }
$dbUrl = if ($env:DATABASE_URL) { $env:DATABASE_URL } else { "postgresql://${pgUser}:${pgPass}@localhost:${pgPort}/${pgDb}" }
$backendPort = if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { "8000" }
$frontendPort = if ($env:FRONTEND_PORT) { $env:FRONTEND_PORT } else { "5173" }

# --- 1. Tool checks ----------------------------------------------------------
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { Fail "Python is not installed or not on PATH. Install Python 3.11+ from https://www.python.org/downloads/ (tick 'Add python to PATH')." }
$pyVersion = (python --version) -replace 'Python ', ''
$pyMajor, $pyMinor = $pyVersion.Split('.')[0..1] | ForEach-Object { [int]$_ }
if ($pyMajor -lt 3 -or ($pyMajor -eq 3 -and $pyMinor -lt 11)) { Fail "Python 3.11+ is required (found $pyVersion)." }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Fail "Node.js 20+ is not installed. Install it from https://nodejs.org/ (LTS)." }
$nodeMajor = [int]((node --version) -replace 'v', '').Split('.')[0]
if ($nodeMajor -lt 20) { Fail "Node.js 20+ is required (found $(node --version)). Update Node." }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Fail "npm is not installed (it comes with Node.js)." }
if (-not (Get-Command psql -ErrorAction SilentlyContinue)) {
  Fail "psql is not on PATH. Install PostgreSQL 16 with the EDB installer (see docs\DEPLOYMENT.md section 2) and tick 'Add to PATH' — or add C:\Program Files\PostgreSQL\16\bin to PATH — then re-run this script."
}
Write-Host "PostgreSQL client: $(psql --version)"

# --- 2. Local Postgres running? ----------------------------------------------
psql -U postgres -h localhost -p $pgPort -tAc "SELECT 1" 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
  Fail "Postgres is not answering on localhost:$pgPort. Start it: open Services (services.msc), find 'postgresql-x64-16', and Start it — then re-run this script."
}
Write-Host "Postgres is answering on localhost:$pgPort."

# --- 3. Role + database -------------------------------------------------------
# psql will ask for the "postgres" superuser password you chose during
# install. The app password is never printed; it is passed to psql in
# the SQL below, not on the command line.
Write-Host "Creating the role/database if missing (psql may ask for the postgres superuser password)..."
$escPass = $pgPass.Replace("'", "''")
$roleExists = psql -U postgres -h localhost -p $pgPort -tAc "SELECT 1 FROM pg_roles WHERE rolname='$pgUser'" 2>$null
if ($roleExists -notmatch '1') {
  psql -U postgres -h localhost -p $pgPort -c "CREATE ROLE `"$pgUser`" LOGIN PASSWORD '$escPass'" | Out-Null
} else {
  psql -U postgres -h localhost -p $pgPort -c "ALTER ROLE `"$pgUser`" WITH LOGIN PASSWORD '$escPass'" | Out-Null
}
$dbExists = psql -U postgres -h localhost -p $pgPort -tAc "SELECT 1 FROM pg_database WHERE datname='$pgDb'" 2>$null
if ($dbExists -notmatch '1') {
  psql -U postgres -h localhost -p $pgPort -c "CREATE DATABASE `"$pgDb`" OWNER `"$pgUser`"" | Out-Null
}
Write-Host "Database '$pgDb' ready (role '$pgUser')."

# --- 4. Data file -------------------------------------------------------------
if (-not (Test-Path data\epiclim_clean.csv)) { Fail "data\epiclim_clean.csv is missing. Copy the file there first (see db\README.md)." }

# --- 5. Python venv + psycopg2 FIRST (migrate/load need it) ------------------
if (-not (Test-Path .venv)) {
  Write-Host "Creating virtual environment (.venv)..."
  python -m venv .venv
}
.venv\Scripts\pip.exe install -q --upgrade pip
.venv\Scripts\pip.exe install -q psycopg2-binary
.venv\Scripts\python.exe -c "import psycopg2"
if ($LASTEXITCODE -ne 0) { Fail "psycopg2 is not installed in .venv. Run: .venv\Scripts\pip install psycopg2-binary" }

# --- 6. Migrations + load ------------------------------------------------------
Write-Host "Applying migrations..."
.venv\Scripts\python.exe db\migrate.py --db $dbUrl
Write-Host "Loading data\epiclim_clean.csv..."
.venv\Scripts\python.exe db\load.py --db $dbUrl

# --- 7. Backend requirements ----------------------------------------------------
Write-Host "Installing backend requirements (this can take a few minutes the first time)..."
.venv\Scripts\pip.exe install -q -r build\backend\requirements.txt pytest

# --- 8. Frontend dependencies ---------------------------------------------------
Write-Host "Installing frontend dependencies..."
Push-Location build\frontend
npm install --no-audit --no-fund
Pop-Location

# --- Summary -------------------------------------------------------------------
Write-Host ""
Write-Host "================ NATIVE SETUP DONE (no Docker) ================"
Write-Host "Database:  Postgres 16 on localhost:$pgPort, database '$pgDb'"
Write-Host "             (TimescaleDB is NOT required - plain Postgres works;"
Write-Host "              the migration leaves disease_reports a plain table.)"
Write-Host "Backend:   start with .\start_native.ps1 - http://127.0.0.1:$backendPort"
Write-Host "Dashboard: start with .\start_native.ps1 - http://127.0.0.1:$frontendPort"
Write-Host "Check the summary above: expect 8,984 rows loaded."
Write-Host "Next:      .\start_native.ps1"
Write-Host "           python scripts\check_env.py   (see what .env still needs)"
Write-Host "==============================================================="
