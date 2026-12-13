$ErrorActionPreference = "Stop"

Write-Host "Starting CodeMind local development stack..." -ForegroundColor Cyan

$Root = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path "$Root\.env")) {
    Copy-Item "$Root\.env.example" "$Root\.env"
    Write-Host "Created .env from .env.example" -ForegroundColor Yellow
}

$ApiVenvPython = "$Root\apps\api\.venv\Scripts\python.exe"
if (-not (Test-Path $ApiVenvPython)) {
    Write-Host "Python venv not found at apps/api/.venv. Create it with python -m venv apps/api/.venv and pip install -e 'apps/api[dev]'." -ForegroundColor Red
    exit 1
}

Push-Location "$Root\apps\api"
& "$Root\apps\api\.venv\Scripts\alembic.exe" upgrade head
Pop-Location

Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\apps\api'; .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\apps\web'; npm.cmd run dev"

Write-Host "API: http://localhost:8000/api/docs" -ForegroundColor Green
Write-Host "Web: http://localhost:5173" -ForegroundColor Green
