# Start the epidemic tracker WITHOUT Docker — Windows PowerShell.
# Usage (repo root, in PowerShell):
#   .\start_native.ps1         start backend + frontend (visible windows)
#   .\start_native.ps1 -Stop   stop them again
# Requires .\setup_native.ps1 to have been run once.
# Backend: uvicorn on http://127.0.0.1:8000 — Frontend: Vite dev on :5173.
# Logs: logs\backend-native.log, logs\frontend-native.log
# PIDs: .native_pids
#
# SAFETY (27 Dec 2026): the old script started both servers with
# -WindowStyle Hidden, so they kept running invisibly after the
# PowerShell window closed — ports stayed busy, a second run failed,
# and the laptop felt "broken" with nothing visible to stop. The
# servers now open in VISIBLE windows you can see and close, and
# this script stops any previous run first, so processes can never
# pile up unseen. Stop with Ctrl+C in each window, or run
# .\start_native.ps1 -Stop / .\stop_native.ps1.
param([switch]$Stop)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Fail($msg) { Write-Error $msg; exit 1 }

function Stop-PreviousRun {
  if (Test-Path .native_pids) {
    Get-Content .native_pids | ForEach-Object {
      $pid = $_.Trim()
      if ($pid -match '^\d+$') {
        try { Stop-Process -Id [int]$pid -ErrorAction Stop; Write-Host "Stopped previous process $pid." } catch { }
      }
    }
    Remove-Item .native_pids -ErrorAction SilentlyContinue
  }
}

if ($Stop) {
  Stop-PreviousRun
  Write-Host "Stopped. If a server window is still open, close it."
  exit 0
}

if (-not (Test-Path .env)) { Fail "No .env file. Run .\setup_native.ps1 first." }
if (-not (Test-Path .venv)) { Fail "No .venv — run .\setup_native.ps1 first." }

# Stop any previous run first: without this, a second start leaves
# two backends and two frontends fighting over ports 8000/5173.
Stop-PreviousRun

# Load .env into the environment (only keys not already set).
Get-Content .env | ForEach-Object {
  $line = $_.Trim()
  if ($line -and -not $line.StartsWith('#') -and $line.Contains('=')) {
    $key, $value = $line.Split('=', 2)
    $key = $key.Trim(); $value = $value.Trim().Trim("'", '"')
    if ($key -and -not (Test-Path "env:$key")) {
      while ($value -match '\$\{([^}]+)\}') {
        $varName = $Matches[1]
        $varValue = if (Test-Path "env:$varName") { (Get-Item "env:$varName").Value } else { "" }
        $value = $value.Replace('${' + $varName + '}', $varValue)
      }
      Set-Item -Path "env:$key" -Value $value
    }
  }
}
if (-not $env:JWT_SECRET) { Fail "JWT_SECRET is empty in .env. Run .\setup_native.ps1 (it generates one) or set it by hand." }

$backendPort = if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { "8000" }
$frontendPort = if ($env:FRONTEND_PORT) { $env:FRONTEND_PORT } else { "5173" }
$pgPort = if ($env:POSTGRES_PORT) { $env:POSTGRES_PORT } else { "5432" }
New-Item -ItemType Directory -Force -Path logs | Out-Null

psql -U postgres -h localhost -p $pgPort -tAc "SELECT 1" 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "Postgres is not running on localhost:$pgPort. Start it in Services (services.msc, 'postgresql-x64-16'), then try again." }

Write-Host "Starting backend (uvicorn) on http://127.0.0.1:$backendPort ..."
Write-Host "Two windows will open — one for the backend, one for the frontend. Close them, or run .\start_native.ps1 -Stop, to stop the app."
# Visible windows (not Hidden): you can see the servers running and
# close them. Hidden windows were the 27 Dec 2026 bug — invisible
# servers that kept ports busy after PowerShell closed.
$backend = Start-Process -FilePath ".venv\Scripts\python.exe" -ArgumentList "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", $backendPort -WorkingDirectory "build\backend" -RedirectStandardOutput "..\..\logs\backend-native.log" -RedirectStandardError "..\..\logs\backend-native.log" -PassThru -WindowStyle Normal

Write-Host "Starting frontend (Vite dev) on http://127.0.0.1:$frontendPort ..."
$frontend = Start-Process -FilePath "npm" -ArgumentList "run", "dev", "--", "--host", "127.0.0.1", "--port", $frontendPort -WorkingDirectory "build\frontend" -RedirectStandardOutput "..\..\logs\frontend-native.log" -RedirectStandardError "..\..\logs\frontend-native.log" -PassThru -WindowStyle Normal

Set-Content .native_pids -Value @($backend.Id, $frontend.Id)

function Wait-ForUrl($url, $seconds, $label) {
  for ($i = 0; $i -lt ($seconds / 2); $i++) {
    try { $r = Invoke-WebRequest -Uri $url -TimeoutSec 2 -UseBasicParsing; if ($r.StatusCode -eq 200) { return $true } } catch { }
    Start-Sleep -Seconds 2
  }
  return $false
}

if (-not (Wait-ForUrl "http://127.0.0.1:$backendPort/" 120 "backend")) {
  Write-Host "Backend did not answer. Last log lines:"; Get-Content logs\backend-native.log -Tail 20
  Fail "see logs\backend-native.log"
}
if (-not (Wait-ForUrl "http://127.0.0.1:$frontendPort/" 60 "frontend")) {
  Write-Host "Frontend did not answer. Last log lines:"; Get-Content logs\frontend-native.log -Tail 20
  Fail "see logs\frontend-native.log"
}

Write-Host ""
Write-Host "================ TRACKER IS RUNNING (native, no Docker) ================"
Write-Host "Dashboard: http://127.0.0.1:$frontendPort"
Write-Host "Backend:   http://127.0.0.1:$backendPort  (docs: /docs)"
Write-Host "Logs:      logs\backend-native.log  logs\frontend-native.log"
Write-Host "Stop:      .\start_native.ps1 -Stop"
Write-Host "======================================================================"
