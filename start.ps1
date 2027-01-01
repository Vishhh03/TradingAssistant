$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting ArthaPulse NSE/BSE Catalyst & Trend Terminal..." -ForegroundColor Cyan

$backendCmd = "Set-Location '$root\backend'; & '$root\backend\.venv\Scripts\python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
$frontendCmd = "Set-Location '$root\frontend'; npm run dev"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd
Start-Process powershell -ArgumentList "-NoExit", "-Command", $frontendCmd

Write-Host "Backend API: http://127.0.0.1:8000/api/health" -ForegroundColor Green
Write-Host "Web Dashboard: http://127.0.0.1:5173" -ForegroundColor Green
