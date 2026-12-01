Write-Host "=====================================================" -ForegroundColor Green
Write-Host "  TOMATOVERSE - Smart Tomato Post-Harvest Platform   " -ForegroundColor Green
Write-Host "=====================================================" -ForegroundColor Green

$root = Split-Path -Parent $MyInvocation.MyCommand.Path

# 1. Start preserved Agriverse360/RootPulse Node sensor bridge (:5001) untouched
Write-Host "[1/3] Starting preserved ESP32 Sensor Bridge on :5001..." -ForegroundColor Green
$nodeBridge = Start-Process -FilePath "node" -ArgumentList "src/index.js" -WorkingDirectory "$root\backend" -PassThru

# 2. Start TOMATOVERSE FastAPI Backend (:8000)
Write-Host "[2/3] Starting TOMATOVERSE FastAPI Backend on :8000..." -ForegroundColor Green
$pyApi = Start-Process -FilePath "python" -ArgumentList "-m uvicorn app.main:app --host 0.0.0.0 --port 8000" -WorkingDirectory "$root\tomatoverse_backend" -PassThru

# 3. Start TOMATOVERSE Vite PWA Frontend (:3000)
Write-Host "[3/3] Starting TOMATOVERSE Frontend on :3000..." -ForegroundColor Green
$viteApp = Start-Process -FilePath "npm.cmd" -ArgumentList "run dev -- --port 3000 --host" -WorkingDirectory "$root\tomatoverse_frontend" -PassThru

Write-Host ""
Write-Host "TOMATOVERSE URL:       http://localhost:3000" -ForegroundColor Yellow
Write-Host "FastAPI Swagger Docs:  http://localhost:8000/docs" -ForegroundColor Yellow
Write-Host "Preserved Sensor API:  http://localhost:5001/api/telemetry/latest" -ForegroundColor Yellow
Write-Host "Press Ctrl+C to stop (or close the spawned windows)." -ForegroundColor Cyan

try {
    Wait-Process -Id $viteApp.Id
} finally {
    if ($nodeBridge -and !$nodeBridge.HasExited) { Stop-Process -Id $nodeBridge.Id -Force }
    if ($pyApi -and !$pyApi.HasExited) { Stop-Process -Id $pyApi.Id -Force }
    if ($viteApp -and !$viteApp.HasExited) { Stop-Process -Id $viteApp.Id -Force }
}
