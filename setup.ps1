# Docker setup (Windows PowerShell) — OPTIONAL now.
# The default setup for the laptop is the NATIVE one (no Docker):
#   .\setup_native.ps1   then   .\start_native.ps1
# Use this script only if you prefer Docker. It does the same thing
# (Postgres 16 + TimescaleDB in a container) instead of local Postgres.
# Usage: .\setup.ps1
# Checks Docker Desktop, starts Postgres 16 + TimescaleDB, applies
# migrations, loads data\epiclim_clean.csv. Stops with a clear message
# if anything is missing. Safe to re-run: migrations and the load are
# idempotent.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Fail($msg) { Write-Error $msg; exit 1 }

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Fail "Docker is not installed or not on PATH. Install Docker Desktop first." }
docker compose version | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "docker compose is not available. Update Docker Desktop." }
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { Fail "Python is not installed or not on PATH." }
python -c "import psycopg2" 2>$null
if ($LASTEXITCODE -ne 0) { Fail "psycopg2 is not installed. Run: pip install psycopg2-binary" }
if (-not (Test-Path data\epiclim_clean.csv)) { Fail "data\epiclim_clean.csv is missing. Copy the file there first (see db\README.md)." }

$pgUser = if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "epidemic" }
# SAFETY (27 Dec 2026): the old script silently used the password
# "changeme" when none was set. A known default password is a
# security hole, so it now stops instead. Set POSTGRES_PASSWORD in
# .env (setup_native generates a random one) and re-run.
$pgPass = if ($env:POSTGRES_PASSWORD) { $env:POSTGRES_PASSWORD } else { Fail "POSTGRES_PASSWORD is not set. Run .\\setup_native.ps1 first (it generates a random password), or set POSTGRES_PASSWORD in .env — do not use 'changeme'." }
$pgDb = if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "epidemic_tracker" }
$pgPort = if ($env:POSTGRES_PORT) { $env:POSTGRES_PORT } else { "5432" }
$dbUrl = if ($env:DATABASE_URL) { $env:DATABASE_URL } else { "postgresql://${pgUser}:${pgPass}@localhost:${pgPort}/${pgDb}" }

Write-Host "Starting Postgres 16 + TimescaleDB..."
docker compose up -d db
Write-Host "Waiting for Postgres to answer..."
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
  docker compose exec -T db pg_isready -U $pgUser -d $pgDb 2>$null | Out-Null
  if ($LASTEXITCODE -eq 0) { $ready = $true; break }
  Start-Sleep -Seconds 2
}
if (-not $ready) { Fail "Postgres did not become ready. Run 'docker compose logs db' to see why." }

Write-Host "Applying migrations..."
python db\migrate.py --db $dbUrl
Write-Host "Loading data\epiclim_clean.csv..."
python db\load.py --db $dbUrl
Write-Host ""
Write-Host "Setup done. Check the summary above: expect 8,984 rows loaded."
