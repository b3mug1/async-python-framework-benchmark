# Full experiment campaign runner
# Запускает полную матрицу экспериментов с resume-поддержкой
# Использование: .\scripts\run_full_campaign.ps1

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot | Split-Path -Parent
$Python = "$ProjectRoot\.venv\Scripts\python.exe"

Write-Host "=== Async Python Framework Benchmark - Full Campaign ===" -ForegroundColor Cyan
Write-Host "Project: $ProjectRoot"
Write-Host "Python: $Python"
Write-Host ""

# Проверка Docker
Write-Host "[1/4] Проверка Docker..." -ForegroundColor Yellow
try {
    $dockerInfo = docker info 2>&1
    if ($dockerInfo -notmatch "Server Version") {
        throw "Docker daemon недоступен"
    }
    Write-Host "Docker OK" -ForegroundColor Green
} catch {
    Write-Host "ОШИБКА: Docker не запущен. Запустите Docker Desktop и повторите." -ForegroundColor Red
    exit 1
}

# Проверка k6
Write-Host "[2/4] Проверка k6..." -ForegroundColor Yellow
try {
    $k6Version = k6 version 2>&1
    Write-Host "k6: $k6Version" -ForegroundColor Green
} catch {
    Write-Host "ОШИБКА: k6 не найден. Установите k6 и добавьте в PATH." -ForegroundColor Red
    exit 1
}

# Проверка Python окружения
Write-Host "[3/4] Проверка Python окружения..." -ForegroundColor Yellow
if (-not (Test-Path $Python)) {
    Write-Host "ОШИБКА: venv не найден: $Python" -ForegroundColor Red
    exit 1
}
Write-Host "Python OK: $Python" -ForegroundColor Green

# Запуск экспериментов
Write-Host "[4/4] Запуск полной матрицы экспериментов (resume mode)..." -ForegroundColor Yellow
Write-Host "Матрица: 3 frameworks x 5 workloads x 5 VUs x 5 repetitions = 375 runs" -ForegroundColor Cyan
Write-Host "Уже завершено: проверяется через --resume"
Write-Host ""

Set-Location $ProjectRoot

# Запуск с resume — не перезапускает уже завершённые задачи
& $Python -m experiments.runner --resume
$exitCode = $LASTEXITCODE

Write-Host ""
if ($exitCode -eq 0) {
    Write-Host "=== Эксперименты завершены успешно ===" -ForegroundColor Green
    
    # Запуск анализа
    Write-Host "Запуск анализа результатов..." -ForegroundColor Yellow
    & $Python -m analysis.analyze --results-root results
    
    Write-Host "Генерация графиков..." -ForegroundColor Yellow
    & $Python -m analysis.plots --metrics results/processed/run_metrics.csv --output results/figures
    
    Write-Host "=== Всё готово! ===" -ForegroundColor Green
    Write-Host "Результаты в: results/processed/"
    Write-Host "Графики в: results/figures/"
} else {
    Write-Host "=== Эксперименты завершились с ошибкой (код: $exitCode) ===" -ForegroundColor Red
    Write-Host "Проверьте logs в results/failed/"
}
