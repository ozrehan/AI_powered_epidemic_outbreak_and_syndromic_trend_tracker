#!/usr/bin/env pwsh
# One-command Render data load — for a friend, no manual steps.
# Run AFTER: Render > New > Blueprint > this repo > Apply (all 3 services Live).
# It asks for ONE thing: the Render External Database URL.
# Then it does everything else: download data, clean it, migrate, load 8,984 rows,
# load hospital data, and create the admin account.
# It never prints the database password, and never sends real SMS/email.
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "=== Epidemic Tracker — one-command Render setup ===" -ForegroundColor Cyan
Write-Host "1. In Render, open epidemic-db > Info > Connections"
Write-Host "2. Copy the External Database URL"
Write-Host ""

$dbUrl = Read-Host "Paste the External Database URL here"
if (-not $dbUrl.StartsWith("postgres://")) {
    Write-Host "That does not look like a Postgres URL. It should start with postgres://" -ForegroundColor Red
    exit 1
}
$env:DATABASE_URL = $dbUrl
Write-Host "Database URL set for this window only. It is not saved to a file." -ForegroundColor Green

if (-not (Test-Path "data/epiclim_clean.csv")) {
    Write-Host ""
    Write-Host "Downloading the data file from Zenodo..." -ForegroundColor Cyan
    curl.exe -L -o $env:TEMP\Final_data.csv https://zenodo.org/records/14580510/files/Final_data.csv
    Write-Host "Cleaning it to data/epiclim_clean.csv..." -ForegroundColor Cyan
    python scripts/clean_epiclim.py $env:TEMP\Final_data.csv data/epiclim_clean.csv
} else {
    Write-Host "data/epiclim_clean.csv already exists, skipping download." -ForegroundColor Green
}

Write-Host ""
Write-Host "Creating the tables..." -ForegroundColor Cyan
python db/migrate.py

Write-Host ""
Write-Host "Loading the data — expect 'Loaded: 8984 rows'..." -ForegroundColor Cyan
python db/load.py --accept-new-version

Write-Host ""
Write-Host "Loading hospital data..." -ForegroundColor Cyan
python db/load_infrastructure.py

Write-Host ""
Write-Host "Creating your admin account..." -ForegroundColor Cyan
$email = Read-Host "Your email (for login)"
$name = Read-Host "Your full name"
python scripts/create_admin.py --email $email --name $name

Write-Host ""
Write-Host "=== Done ===" -ForegroundColor Green
Write-Host "Now, in Render:"
Write-Host "  epidemic-frontend > Environment: VITE_API_URL = your backend URL, then redeploy"
Write-Host "  epidemic-backend > Environment: CORS_ORIGINS = your frontend URL, then redeploy"
Write-Host "Check: your backend URL + /trend?state=Maharashtra&disease=Dengue&weeks=1  should show total 10548"
