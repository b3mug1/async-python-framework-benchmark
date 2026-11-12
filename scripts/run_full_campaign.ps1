# Full experiment campaign runner
# Запускает полную матрицу экспериментов с resume-поддержкой
# Использование: .\scripts\run_full_campaign.ps1

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot | Split-Path -Parent
$Python = "$ProjectRoot\.venv\Scripts\python.exe"

Write-Host "=== Async Python Framework Benchmark - Full Campaign ==="
Write-Host "Project: $ProjectRoot"
Write-Host "Python: $Python"
Write-Host ""

# Проверка Docker
Write-Host "[1/4] Проверка Docker..."
$dockerInfo = docker info 2>&1
if ($dockerInfo -notmatch "Server Version") {
    Write-Host "ОШИБКА: Docker не запущен. Запустите Docker Desktop и повторите."
    exit 1
}
Write-Host "Docker OK"

# Проверка k6
Write-Host "[2/4] Проверка k6..."
$k6Version = k6 version 2>&1
Write-Host "k6: $k6Version"

# Проверка Python окружения
Write-Host "[3/4] Проверка Python окружения..."
if (-not (Test-Path $Python)) {
    Write-Host "ОШИБКА: venv не найден: $Python"
    exit 1
}
Write-Host "Python OK: $Python"

# Запуск экспериментов
Write-Host "[4/4] Запуск полной матрицы экспериментов (resume mode)..."
Write-Host "Матрица: 3 frameworks x 5 workloads x 5 VUs x 5 repetitions = 375 runs"
Write-Host ""

Set-Location $ProjectRoot

# Запуск с -u (unbuffered) и --resume — не перезапускает уже завершённые задачи
$ErrorActionPreference = "Continue"
& $Python -u -m experiments.runner --resume
$exitCode = $LASTEXITCODE
$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "=== Этап экспериментов завершён (код: $exitCode) ==="

# Запуск анализа и построения графиков в любом случае по завершении кампании
Write-Host "Запуск анализа результатов..."
& $Python -u -m analysis.analyze --results-root results

Write-Host "Генерация графиков..."
& $Python -u -m analysis.plots --metrics results/processed/run_metrics.csv --output results/figures

if ($exitCode -eq 0) {
    Write-Host "=== Всё готово без ошибок! ==="
} else {
    Write-Host "=== Завершено с ошибками в отдельных запусках (код: $exitCode). Проверьте results/processed/failed_experiments.csv ==="
}
exit $exitCode
