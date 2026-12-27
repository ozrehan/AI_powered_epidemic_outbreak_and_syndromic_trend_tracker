# Stop a native (no-Docker) run started by .\start_native.ps1.
# Usage (repo root, in PowerShell):  .\stop_native.ps1
# (Same as .\start_native.ps1 -Stop.)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (Test-Path .native_pids) {
  Get-Content .native_pids | ForEach-Object {
    $pid = $_.Trim()
    if ($pid -match '^\d+$') {
      try { Stop-Process -Id [int]$pid -ErrorAction Stop; Write-Host "Stopped process $pid." } catch { }
    }
  }
  Remove-Item .native_pids -ErrorAction SilentlyContinue
} else {
  Write-Host "Nothing to stop — no .native_pids file (no native run started)."
}
