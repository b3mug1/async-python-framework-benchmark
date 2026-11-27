# Results (Full Campaign Checkpoint — 353 Completed Runs)

> Заполнено на основе фактически сохранённых агрегированных таблиц в `results/processed/` (`run_metrics.csv`, `descriptive_statistics.csv`, `pairwise_tests.csv`, `failed_experiments.csv`). Незавершённые ячейки (`cpu_bound` при высоких `VUs` для `fastapi` и `sanic`) не заполнены оценками и явно отмечены как `n=0` или `n=2`.

## Experimental environment

- Date/time window: `2026-11-12T12:05:57+00:00` – `2026-11-16T18:11:00+00:00` UTC (`353` завершённых запуска в `run_metrics.csv`, `68` неуспешных попыток в `failed_experiments.csv`)
- Operating system and kernel: `Windows-11-10.0.26300-SP0` (хост; контейнеры работают через Docker Desktop Linux engine / WSL2)
- CPU model and logical/physical core counts: `AMD Ryzen 5 7535HS with Radeon Graphics` — 6 физических ядер, 12 логических потоков
- RAM: `16,438,312,960` байт (~15.31 GiB)
- Python and framework/server versions:
  - Хост и контейнеры: Python `3.12.16` (образ `python:3.12.16-slim-bookworm`)
  - FastAPI `0.162.4` (Starlette `1.10.0`, Uvicorn `0.54.0`, 1 worker, `reload=false`, `access_log=false`)
  - aiohttp `3.14.5` (`aiohttp.web.run_app`, 1 worker, `reload=false`, `access_log=false`)
  - Sanic `25.12.1` (Sanic native server, 1 worker, `reload=false`, `access_log=false`)
  - Общие зависимости: `asyncpg 0.32.0`, `pydantic 2.14.3`; БД: `postgres:17.11-alpine3.23`
- Container CPU/memory limits: `2.0` CPU и `1,073,741,824` байт (`1 GiB`) для каждого контейнера приложения и контейнера PostgreSQL; пул БД: `min_size=5`, `max_size=20`
- k6 version and host placement: `k6.exe v2.3.0 (commit/e088784614, go1.26.8, windows/amd64)`, запускается на хосте (`http://127.0.0.1:8000`)
- Randomization seed: `20261112`
- Warm-up / measurement duration / repetitions: `15s` warm-up / `60s` measurement / плановых повторений `5` (фактически `n=4..8` в большинстве ячеек, `n=0..2` в `cpu_bound` при `VU >= 50` для `fastapi` и `sanic`)
- Failed or interrupted attempts: `68` записей в `failed_experiments.csv`:
  - ошибки HTTP-запросов / таймауты при блокировке event loop в `cpu_bound` при `VU=50, 100, 200` у `fastapi` и `sanic` (около 30 попыток на фазах `warm-up` и `measurement`);
  - таймауты и ошибки сбора метрик `docker stats --no-stream` (`Resource collection failed`);
  - прерывания раннера (`runner stopped before the experiment completed`);
  - сбои запуска контейнера (`docker compose up`);
  - `6` ранних пилотных сбоев парсинга `k6_summary` (исправлено до основной кампании).
- Load-generator or host saturation flags: `33` из `353` завершённых запусков имеют флаг `load_generator_saturation_suspected: True` (пиковый CPU хоста достигал `100.0%`). Значения `load_generator_max_cpu_percent` для `k6.exe` составили `0.0%` во всех 353 запусках (особенность сэмплинга процесса `k6.exe` через `psutil` на Windows).

## Protocol deviations

1. **Неполное покрытие `cpu_bound` при высокой конкурентности (`VU=50, 100, 200`):** из-за синхронной блокировки единственного event loop (`250 000` итераций) на `fastapi` (`n=0` при `VU=50, 100, 200`) и `sanic` (`n=2` при `VU=50`, `n=0` при `VU=100, 200`) запросы начинали завершаться с ошибками/таймаутами, что фиксировалось раннером как провал проверки безошибочности. Только `aiohttp` завершил прогоны `cpu_bound` без HTTP-ошибок (`n=5, 4, 5`).
2. **Неравномерное число повторений (`n=4..8`):** часть ячеек имеет `n=4` (из-за отдельных сбоев `docker stats` или прерываний), а часть `n=6..8` (из-за повторных запусков пилотных и возобновлённых серий).
3. **Восстановление `p99` для первых 3 запусков:** в `3` из `353` запусков `p99_latency_ms` вычислен линейной интерполяцией из `k6_raw` (`k6_raw_empirical_linear`), в остальных `350` — получен напрямую из `k6_summary`.
4. **Нулевой CPU `k6.exe` и удаление сырых директорий:** метрика CPU самого процесса `k6.exe` записалась как `0.0%`, поэтому индикатор насыщения опирается на общую загрузку CPU хоста. В текущей рабочей копии директории `results/raw/` и `results/failed/` очищены, сохранены итоговые таблицы в `results/processed/` и графики в `results/figures/`.

## Descriptive performance results (`results/processed/descriptive_statistics.csv`)

Во всех `353` завершённых запусках `failed_requests = 0`. Ниже приведены средние значения по независимым запускам (`n`).

| Workload | VUs | Framework | n | RPS mean | P95 mean (ms) | P99 mean (ms) | App CPU mean (%) | App RAM mean (MiB) |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| `http` | 1 | `aiohttp` | 6 | 484.48 | 2.95 | 5.67 | 46.47 | 40.20 |
| `http` | 1 | `fastapi` | 7 | 466.31 | 3.06 | 5.57 | 51.36 | 38.92 |
| `http` | 1 | `sanic` | 8 | 499.16 | 2.80 | 5.51 | 42.54 | 120.97 |
| `http` | 10 | `aiohttp` | 5 | 1923.29 | 9.42 | 15.15 | 95.67 | 41.12 |
| `http` | 10 | `fastapi` | 6 | 1545.99 | 12.69 | 18.81 | 96.56 | 39.85 |
| `http` | 10 | `sanic` | 5 | 1993.43 | 9.76 | 15.12 | 84.37 | 112.48 |
| `http` | 50 | `aiohttp` | 5 | 2176.34 | 38.25 | 53.87 | 87.34 | 41.38 |
| `http` | 50 | `fastapi` | 5 | 1532.24 | 57.22 | 82.29 | 103.31 | 39.74 |
| `http` | 50 | `sanic` | 7 | 2318.07 | 39.42 | 57.04 | 96.32 | 111.52 |
| `http` | 100 | `aiohttp` | 5 | 1902.61 | 80.58 | 109.88 | 99.40 | 42.53 |
| `http` | 100 | `fastapi` | 5 | 1284.26 | 125.54 | 310.24 | 98.73 | 42.12 |
| `http` | 100 | `sanic` | 4 | 1994.17 | 84.94 | 143.04 | 96.02 | 113.36 |
| `http` | 200 | `aiohttp` | 5 | 2232.85 | 141.21 | 202.51 | 96.60 | 44.86 |
| `http` | 200 | `fastapi` | 5 | 1328.61 | 235.65 | 540.86 | 95.94 | 42.87 |
| `http` | 200 | `sanic` | 5 | 2041.54 | 159.93 | 235.04 | 98.07 | 115.40 |
| `json` | 1 | `aiohttp` | 5 | 404.96 | 3.54 | 6.57 | 52.04 | 40.29 |
| `json` | 1 | `fastapi` | 6 | 452.22 | 3.06 | 5.37 | 55.98 | 38.60 |
| `json` | 1 | `sanic` | 6 | 454.24 | 3.51 | 5.79 | 50.48 | 112.17 |
| `json` | 10 | `aiohttp` | 5 | 1294.27 | 13.30 | 21.37 | 98.41 | 41.50 |
| `json` | 10 | `fastapi` | 5 | 1074.53 | 18.20 | 26.88 | 101.94 | 39.12 |
| `json` | 10 | `sanic` | 5 | 1571.61 | 12.27 | 18.44 | 102.71 | 111.64 |
| `json` | 50 | `aiohttp` | 5 | 1413.21 | 69.94 | 105.65 | 105.23 | 41.05 |
| `json` | 50 | `fastapi` | 5 | 1184.69 | 77.39 | 118.33 | 106.07 | 40.29 |
| `json` | 50 | `sanic` | 4 | 1504.51 | 56.16 | 83.56 | 104.95 | 111.65 |
| `json` | 100 | `aiohttp` | 5 | 1350.61 | 118.33 | 159.44 | 106.22 | 43.56 |
| `json` | 100 | `fastapi` | 4 | 1087.79 | 146.96 | 206.69 | 104.60 | 41.88 |
| `json` | 100 | `sanic` | 5 | 1619.32 | 105.37 | 151.28 | 108.09 | 113.43 |
| `json` | 200 | `aiohttp` | 4 | 1300.18 | 230.38 | 956.68 | 102.63 | 44.33 |
| `json` | 200 | `fastapi` | 4 | 1089.66 | 275.97 | 914.11 | 98.29 | 43.09 |
| `json` | 200 | `sanic` | 5 | 1511.38 | 196.14 | 427.16 | 96.89 | 114.62 |
| `io_bound` | 1 | `aiohttp` | 5 | 18.24 | 55.39 | 62.13 | 23.01 | 40.30 |
| `io_bound` | 1 | `fastapi` | 6 | 18.31 | 55.74 | 62.59 | 23.45 | 38.15 |
| `io_bound` | 1 | `sanic` | 5 | 17.56 | 58.14 | 115.93 | 27.11 | 111.21 |
| `io_bound` | 10 | `aiohttp` | 4 | 175.16 | 57.90 | 69.22 | 29.71 | 40.18 |
| `io_bound` | 10 | `fastapi` | 4 | 177.86 | 58.83 | 71.21 | 37.65 | 38.65 |
| `io_bound` | 10 | `sanic` | 5 | 175.58 | 71.14 | 102.31 | 33.72 | 111.40 |
| `io_bound` | 50 | `aiohttp` | 5 | 862.23 | 68.12 | 91.41 | 58.52 | 40.31 |
| `io_bound` | 50 | `fastapi` | 5 | 797.74 | 79.62 | 112.05 | 78.58 | 39.82 |
| `io_bound` | 50 | `sanic` | 5 | 868.52 | 67.93 | 91.48 | 59.71 | 112.21 |
| `io_bound` | 100 | `aiohttp` | 5 | 1547.49 | 87.51 | 120.26 | 84.69 | 41.58 |
| `io_bound` | 100 | `fastapi` | 4 | 1111.42 | 145.53 | 612.62 | 97.17 | 41.80 |
| `io_bound` | 100 | `sanic` | 5 | 1536.70 | 83.42 | 114.52 | 77.95 | 112.34 |
| `io_bound` | 200 | `aiohttp` | 5 | 2151.41 | 133.43 | 177.17 | 99.57 | 42.43 |
| `io_bound` | 200 | `fastapi` | 5 | 1365.12 | 249.37 | 469.53 | 107.57 | 44.28 |
| `io_bound` | 200 | `sanic` | 4 | 2049.38 | 162.73 | 383.56 | 96.90 | 115.84 |
| `database` | 1 | `aiohttp` | 5 | 282.86 | 5.30 | 8.64 | 59.82 | 40.32 |
| `database` | 1 | `fastapi` | 5 | 259.59 | 6.15 | 10.91 | 61.72 | 38.98 |
| `database` | 1 | `sanic` | 5 | 260.34 | 6.12 | 9.75 | 59.43 | 111.48 |
| `database` | 10 | `aiohttp` | 5 | 1015.12 | 15.92 | 23.46 | 103.26 | 42.05 |
| `database` | 10 | `fastapi` | 5 | 695.11 | 26.75 | 43.45 | 106.50 | 40.09 |
| `database` | 10 | `sanic` | 5 | 1145.18 | 15.64 | 23.64 | 103.85 | 111.82 |
| `database` | 50 | `aiohttp` | 5 | 844.60 | 118.88 | 226.79 | 111.90 | 43.22 |
| `database` | 50 | `fastapi` | 5 | 810.45 | 121.85 | 187.99 | 105.62 | 40.88 |
| `database` | 50 | `sanic` | 4 | 913.37 | 100.34 | 353.73 | 98.71 | 113.15 |
| `database` | 100 | `aiohttp` | 5 | 800.73 | 336.79 | 506.03 | 105.08 | 42.14 |
| `database` | 100 | `fastapi` | 6 | 775.54 | 359.97 | 746.39 | 110.87 | 42.18 |
| `database` | 100 | `sanic` | 5 | 1065.12 | 250.39 | 383.69 | 101.87 | 113.04 |
| `database` | 200 | `aiohttp` | 6 | 930.67 | 604.77 | 1153.90 | 103.32 | 43.86 |
| `database` | 200 | `fastapi` | 5 | 685.51 | 845.23 | 1754.23 | 109.36 | 44.29 |
| `database` | 200 | `sanic` | 7 | 959.69 | 656.35 | 1292.98 | 101.79 | 115.15 |
| `cpu_bound` | 1 | `aiohttp` | 6 | 16.36 | 81.21 | 105.48 | 107.29 | 40.75 |
| `cpu_bound` | 1 | `fastapi` | 5 | 18.63 | 66.97 | 82.23 | 107.33 | 38.38 |
| `cpu_bound` | 1 | `sanic` | 5 | 15.07 | 96.03 | 151.95 | 111.58 | 111.50 |
| `cpu_bound` | 10 | `aiohttp` | 5 | 15.34 | 1121.24 | 2179.39 | 103.96 | 42.82 |
| `cpu_bound` | 10 | `fastapi` | 5 | 15.65 | 1162.27 | 2169.13 | 106.78 | 42.75 |
| `cpu_bound` | 10 | `sanic` | 5 | 16.55 | 1290.41 | 2431.61 | 104.23 | 115.70 |
| `cpu_bound` | 50 | `aiohttp` | 5 | 17.66 | 3272.44 | 3525.76 | 106.69 | 44.82 |
| `cpu_bound` | 50 | `fastapi` | 0 | — | — | — | — | — |
| `cpu_bound` | 50 | `sanic` | 2 | 20.12 | 3551.05 | 32371.16 | 109.05 | 115.91 |
| `cpu_bound` | 100 | `aiohttp` | 4 | 13.91 | 8573.82 | 8801.59 | 105.64 | 45.28 |
| `cpu_bound` | 100 | `fastapi` | 0 | — | — | — | — | — |
| `cpu_bound` | 100 | `sanic` | 0 | — | — | — | — | — |
| `cpu_bound` | 200 | `aiohttp` | 5 | 16.08 | 24491.34 | 26999.48 | 106.05 | 47.12 |
| `cpu_bound` | 200 | `fastapi` | 0 | — | — | — | — | — |
| `cpu_bound` | 200 | `sanic` | 0 | — | — | — | — | — |

## Key statistically significant pairwise findings (`pairwise_tests.csv`, `p_holm < 0.05`)

- **`http`:** при `VU=10` Sanic опережает FastAPI по RPS (`+447.44` req/s, `p_holm=0.0449`); при `VU=50` и aiohttp (`+644.10` req/s, `p_holm=0.0001`), и Sanic (`+785.83` req/s, `p_holm<0.0001`) значимо превосходят FastAPI по RPS и имеют существенно меньшую задержку `p95` и `p99` (`p_holm <= 0.0012`).
- **`json`:** при `VU=100` Sanic значимо быстрее FastAPI по RPS (`+531.53` req/s, `p_holm=0.0476`), `p95` (`-41.59` мс, `p_holm=0.0476`) и `p99` (`-55.42` мс, `p_holm=0.0476`).
- **`io_bound`:** при `VU=200` aiohttp значимо превосходит FastAPI по RPS (`+786.29` req/s, `p_holm=0.0299`).
- **`database`:** при `VU=10` Sanic значимо превосходит FastAPI по RPS (`+450.07` req/s, `p_holm=0.0450`).
- **`cpu_bound`:** при `VU=1` FastAPI имеет меньшую задержку `p95` (`-14.24` мс, `p_holm=0.0397`) и `p99` (`-23.24` мс, `p_holm=0.0285`) по сравнению с aiohttp.
- **Memory (`mean_memory_mib`):** практически во всех измеренных ячейках всех 5 нагрузок Sanic потребляет статистически значимо больше памяти (`~111–121 MiB`), чем FastAPI (`~38–44 MiB`) и aiohttp (`~40–47 MiB`).

## Resource consumption

- **Application container CPU:** Один рабочий процесс упирается в потолок ~1 логического ядра (`95–112%` в шкале Docker `200%`) уже при `VU=10` на `http`, `json`, `database` и `cpu_bound`. В `io_bound` загрузка CPU растёт постепенно с ростом конкурентности (`23–27%` при `VU=1` до `97–108%` при `VU=200`), причём у FastAPI при `VU=50` загрузка CPU заметно выше (`78.6%` против `58.5–59.7%` у aiohttp и Sanic).
- **Application container memory:** Sanic стабильно потребляет ~`111.2–121.0 MiB`, FastAPI — `38.2–44.3 MiB`, aiohttp — `40.2–47.1 MiB`.
- **PostgreSQL container (`database` workload):** среднее потребление CPU контейнера БД находилось в диапазоне `13.7–53.8%`, памяти — `28.2–70.9 MiB`.
- **Host & k6:** `33` из `353` запусков отмечены флагом насыщения генератора/хоста (`host_max_cpu_percent` до `100.0%`). Метрика CPU процесса `k6.exe` во всех запусках зафиксирована как `0.0%`.

## Research questions and hypotheses

- **RQ1 (workload differences):** Подтверждены выраженные различия по типам нагрузки: в `http`, `json`, `io_bound` и `database` при росте конкурентности `Sanic` и `aiohttp` опережают `FastAPI`, тогда как в `cpu_bound` при `VU=1` быстрее `FastAPI`, а при высокой конкурентности (`VU >= 50`) `FastAPI` и `Sanic` массово отказывают по таймаутам/ошибкам запросов, в отличие от `aiohttp`.
- **RQ2 (concurrency scaling):** В `io_bound` пропускная способность растёт почти линейно до `VU=100–200` (`~18` -> `~2151` req/s у `aiohttp`); в `http`, `json` и `database` наступает насыщение на `VU=10–50` с последующим ростом хвостовых задержек `p95`/`p99`; в `cpu_bound` RPS стагнирует на `~14–20` req/s при катастрофическом росте задержек (`> 24` с на `VU=200` у `aiohttp`) и массовых сбоях у `FastAPI`/`Sanic`.
- **RQ3 (performance vs. resource trade-offs):** Более высокая пропускная способность `Sanic` сопровождается примерно `2.5–3.1×` более высоким базовым потреблением RAM (`~112–121 MiB` против `~38–47 MiB`). В `io_bound` `FastAPI` тратит больше CPU на единицу пропускной способности при `VU=50–200`.
- **H1 (rankings vary across workloads):** **Supported** — лидер и относительное ранжирование меняются между `cpu_bound` (`VU=1`: FastAPI), `json`/`database` (Sanic), `http`/`io_bound` при `VU=200` (aiohttp/Sanic) и по устойчивости под блокирующей нагрузкой (`aiohttp`).
- **H2 (concurrency affects frameworks differently):** **Supported** — `FastAPI` выходит на плато раньше в `http`, `json` и `io_bound`, а в `cpu_bound` при `VU >= 50` `FastAPI` и `Sanic` теряют способность завершать прогоны без ошибок.
- **H3 (higher throughput does not imply lower resource use):** **Supported** — `Sanic` демонстрирует самую высокую пропускную способность во многих сценариях при самом высоком потреблении RAM (`~2.5–3.1×`), а в `cpu_bound` при `VU >= 50` `aiohttp` сохраняет работоспособность при сопоставимом CPU (`~106%`).

## Figures

Семь графиков сгенерированы в `results/figures/` (PNG, PDF, SVG):
1. `results/figures/throughput_vs_concurrency`
2. `results/figures/p95_latency_vs_concurrency`
3. `results/figures/p99_latency_vs_concurrency`
4. `results/figures/cpu_utilization_comparison`
5. `results/figures/memory_consumption_comparison`
6. `results/figures/framework_performance_by_workload`
7. `results/figures/throughput_latency_tradeoff`
