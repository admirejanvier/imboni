<#
  Starts Imboni locally: the Django backend (port 8000) and the Next.js
  frontend (port 3000), each in its own window, then opens the browser.
  Close the two server windows to stop Imboni.
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"

# PostgreSQL must be running (it normally starts with Windows).
$pg = Get-Service -Name "postgresql*" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($pg -and $pg.Status -ne "Running") {
    Write-Host "PostgreSQL is not running. Starting it (may ask for administrator permission)..."
    Start-Process powershell -Verb RunAs -ArgumentList "-Command Start-Service '$($pg.Name)'" -Wait
}

Write-Host "Starting the backend (Django) on http://127.0.0.1:8000 ..."
Start-Process powershell -WorkingDirectory $backend -ArgumentList @(
    "-NoExit", "-Command",
    "`$Host.UI.RawUI.WindowTitle = 'Imboni backend (close to stop)'; .\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000"
)

Write-Host "Starting the frontend (Next.js) on http://localhost:3000 ..."
Start-Process powershell -WorkingDirectory $frontend -ArgumentList @(
    "-NoExit", "-Command",
    "`$Host.UI.RawUI.WindowTitle = 'Imboni frontend (close to stop)'; npm run dev -- --port 3000"
)

Write-Host "Waiting for Imboni to be ready..."
for ($i = 0; $i -lt 60; $i++) {
    try {
        Invoke-WebRequest -UseBasicParsing "http://localhost:3000/api/v1/health/" -TimeoutSec 5 | Out-Null
        Write-Host "Imboni is ready." -ForegroundColor Green
        Start-Process "http://localhost:3000"
        exit 0
    } catch { Start-Sleep -Seconds 3 }
}
Write-Host "Imboni did not respond yet. Look at the two server windows for errors, then open http://localhost:3000" -ForegroundColor Yellow
