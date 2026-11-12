# Full experiment campaign runner
# Запускает полную матрицу экспериментов с resume-поддержкой
# Использование: .\scripts\run_full_campaign.ps1

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$ProjectRoot = $PSScriptRoot | Split-Path -Parent
$Python = "$ProjectRoot\.venv\Scripts\python.exe"

Write-Host "=== Async Python Framework Benchmark - Full Campaign ==="
Write-Host "Project: $ProjectRoot"
Write-Host "Python: $Python"
Write-Host ""

# Проверка Docker
Write-Host "[1/4] Checking Docker..."
$dockerVersion = (docker info --format '{{.ServerVersion}}' 2>$null)
if ($LASTEXITCODE -ne 0 -or -not $dockerVersion) {
    Write-Host "ERROR: Docker daemon is unavailable. Start Docker Desktop and retry."
    exit 1
}
Write-Host "Docker Server Version: $dockerVersion"

# Проверка k6
Write-Host "[2/4] Checking k6..."
$k6Version = (k6 version 2>&1)
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: k6 not found in PATH."
    exit 1
}
Write-Host "k6: $k6Version"

# Проверка Python окружения
Write-Host "[3/4] Checking Python venv..."
if (-not (Test-Path $Python)) {
    Write-Host "ERROR: venv not found: $Python"
    exit 1
}
Write-Host "Python OK: $Python"

# Запуск экспериментов
Write-Host "[4/4] Starting full matrix (resume mode)..."
Write-Host "Matrix: 3 frameworks x 5 workloads x 5 VUs x 5 repetitions = 375 runs"
Write-Host ""

Set-Location $ProjectRoot

# Запуск с -u (unbuffered) и --resume — не перезапускает уже завершённые задачи
$ErrorActionPreference = "Continue"
& $Python -u -m experiments.runner --resume
$exitCode = $LASTEXITCODE
$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "=== Experiments phase finished (exit code: $exitCode) ==="

# Запуск анализа и построения графиков в любом случае по завершении кампании
Write-Host "Running analysis..."
& $Python -u -m analysis.analyze --results-root results

Write-Host "Generating plots..."
& $Python -u -m analysis.plots --metrics results/processed/run_metrics.csv --output results/figures

if ($exitCode -eq 0) {
    Write-Host "=== Campaign finished cleanly! ==="
} else {
    Write-Host "=== Campaign finished with failures in individual runs (exit code: $exitCode). Check results/processed/failed_experiments.csv ==="
}
exit $exitCode
