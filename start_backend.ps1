$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating Python virtual environment..."
    python -m venv .venv
    & $VenvPython -m pip install --upgrade pip
    & $VenvPython -m pip install -r backend\requirements.txt
}

Write-Host "Starting FastAPI backend at http://127.0.0.1:8000 ..."
& $VenvPython -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
