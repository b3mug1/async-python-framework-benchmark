# Results (Pilot Checkpoint)

> Заполнено на основе фактически сохранённых завершённых запусков из `results/raw/` и derived-таблиц в `results/processed/` (`run_metrics.csv`, `descriptive_statistics.csv`, `pairwise_tests.csv`, `failed_experiments.csv`). Незапущенные ячейки матрицы не заполнены оценками.

## Experimental environment

- Date/time window: `2026-11-12T12:05:57+00:00` – `2026-11-12T12:39:12+00:00` UTC (повторные пилотные серии; 6 завершённых запусков в `results/raw/`, 6 ранних неудачных попыток в `results/failed/` в окне `11:56`–`12:02` UTC)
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
- Git commit: `2f78b7b0e92ddf6b5d93ff59029fd07bf631b66a` (во время запусков `12:34`–`12:39` UTC флаг `git_worktree_clean` был `false`; в более ранних запусках `12:05`–`12:09` поле отсутствовало в старой схеме метаданных)
- Randomization seed: `20261112`
- Warm-up / measurement duration / repetitions: `15s` warm-up / `60s` measurement / плановых повторений `5` (на текущий момент выполнено по `2` запуска `http`, `VU=1` на фреймворк; оба раза с `repetition=1` из-за двух запусков `--pilot`)
- Failed or interrupted attempts: `6` неудачных попыток в `results/failed/` (по 2 на каждый фреймворк, `http`, `VU=1`, `repetition=1`), все с причиной `ValueError: k6 summary is missing metric 'http_reqs'` на фазе warm-up (до исправления парсинга плоской схемы `k6 summary` в коммитах `75262f8` / `ae33715`)
- Load-generator or host saturation flags: `0` сработавших флагов (`load_generator_saturation_suspected: false`, `quality_flags: []` во всех 6 завершённых запусках). Максимальный зафиксированный CPU хоста — `92.3%` (запуск `experiment_20261112T123410_b46086eb`, при пороге флага `95.0%`). *Примечание:* `load_generator_mean_cpu_percent` и `load_generator_max_cpu_percent` во всех 6 запусках записались как `0.0%` (требует проверки сэмплинга процесса `k6.exe` в Windows).

## Protocol deviations

1. **Только пилотный срез матрицы:** Выполнены 6 завершённых запусков из 375 запланированных (только нагрузка `http` при `VUs=1`). Нагрузки `json`, `io_bound`, `database`, `cpu_bound` и уровни конкурентности `10`, `50`, `100`, `200` не запускались.
2. **Дублирование `repetition=1` вместо `repetition=1..2`:** Два последовательных прогона `--pilot` (в `12:05–12:09` UTC и `12:34–12:39` UTC) записали оба запуска с `repetition=1` и одинаковым `task_key`. Скрипт `analysis/analyze.py` агрегирует все 6 записей из `results/raw/` как `n=2` на фреймворк; при запуске полной матрицы с `--resume` будут пропущены 3 уже завершённые подписи задач (`repetition=1` для `http`, `VU=1`), а оставшиеся 372 задачи (включая `repetition=2..5`) предстоит выполнить.
3. **Восстановление `p99` из сырых точек k6:** В первых трёх запусках (`12:05–12:09` UTC) `k6_summary.json` не содержал `p(99)` (в `metadata.json` записано `0.0`). При анализе в `analysis/analyze.py` значения `p99_latency_ms` были вычислены методом линейной интерполяции из `k6_raw.json` (`p99_source=k6_raw_empirical_linear`): `7.277 мс` (aiohttp), `5.253 мс` (sanic), `5.635 мс` (fastapi). В запусках `12:34–12:39` UTC значения получены напрямую из `k6_summary` (`5.739 мс`, `6.672 мс`, `5.977 мс`).
4. **Состояние рабочего дерева:** Вторая серия пилотных запусков выполнялась при `git_worktree_clean: false` (с локальными исправлениями до последующих коммитов `6dbef99`–`a85c458`).

## Raw run records (`results/processed/run_metrics.csv`)

| Experiment ID | Framework | Workload | VUs | Rep (meta) | Total reqs | Failed | RPS | Mean (ms) | Median (ms) | P95 (ms) | P99 (ms) | P99 source | App CPU (%) | App RAM mean (MiB) | Host max CPU (%) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| `experiment_20261112T120557_f556e444` | aiohttp | `http` | 1 | 1 | 26686 | 0 | 444.76 | 2.04 | 1.68 | 3.54 | 7.28 | `k6_raw_empirical_linear` | 40.83 | 40.48 | 75.6 |
| `experiment_20261112T120734_9cf8296f` | sanic | `http` | 1 | 1 | 30553 | 0 | 509.19 | 1.79 | 1.65 | 2.76 | 5.25 | `k6_raw_empirical_linear` | 42.67 | 112.35 | 67.5 |
| `experiment_20261112T120917_9f4911e1` | fastapi | `http` | 1 | 1 | 28065 | 0 | 467.73 | 1.95 | 1.68 | 3.10 | 5.63 | `k6_raw_empirical_linear` | 49.37 | 37.96 | 66.9 |
| `experiment_20261112T123410_b46086eb` | aiohttp | `http` | 1 | 1 | 25437 | 0 | 423.95 | 2.12 | 1.72 | 3.21 | 5.74 | `k6_summary` | 48.87 | 38.70 | 92.3 |
| `experiment_20261112T123541_392004fe` | sanic | `http` | 1 | 1 | 27011 | 0 | 450.18 | 1.99 | 1.69 | 3.14 | 6.67 | `k6_summary` | 45.38 | 111.40 | 76.5 |
| `experiment_20261112T123724_45f23d27` | fastapi | `http` | 1 | 1 | 26854 | 0 | 447.56 | 2.03 | 1.70 | 3.33 | 5.98 | `k6_summary` | 46.26 | 38.38 | 59.9 |

## Descriptive performance results (`results/processed/descriptive_statistics.csv`)

Значения ниже приведены строго по `descriptive_statistics.csv`; `n` — число сохранённых завершённых запусков в `results/raw/`. При `n=2` `t`-основанные 95% доверительные интервалы (`df=1`, `t_0.975,1 ≈ 12.706`) крайне широки и могут включать отрицательные границы для положительных величин.

| Workload | Framework | VUs | Independent runs (n) | Throughput mean [95% CI] (req/s) | P95 mean [95% CI] (ms) | P99 mean [95% CI] (ms) | App CPU mean [95% CI] (%) | App memory mean [95% CI] (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `http` | `aiohttp` | 1 | 2 | 434.35 [302.13, 566.58] | 3.38 [1.28, 5.47] | 6.51 [-3.27, 16.28] | 44.85 [-6.26, 95.96] | 39.59 [28.28, 50.90] |
| `http` | `fastapi` | 1 | 2 | 457.65 [329.50, 585.80] | 3.22 [1.75, 4.69] | 5.81 [3.63, 7.98] | 47.82 [28.08, 67.55] | 38.17 [35.47, 40.86] |
| `http` | `sanic` | 1 | 2 | 479.68 [104.75, 854.61] | 2.95 [0.56, 5.34] | 5.96 [-3.05, 14.98] | 44.03 [26.78, 61.27] | 111.88 [105.82, 117.93] |
| `json`, `io_bound`, `database`, `cpu_bound` | — | 1–200 | 0 | `[не измерено]` | `[не измерено]` | `[не измерено]` | `[не измерено]` | `[не измерено]` |

## Pairwise comparisons (`results/processed/pairwise_tests.csv`)

Поскольку `n=2 < 5`, во всех парах применён двусторонний тест Манна–Уитни (`Mann-Whitney U test`) с поправкой Холма (`p_holm`), доверительным интервалом Уэлча–Саттертуэйта для разности средних и оценками размера эффекта `Hedges' g` / `rank-biserial correlation`. Все тесты носят строго разведочный (exploratory) характер.

| Workload | VUs | Metric | Comparison (first − second) | Difference [95% CI] | Relative difference (%) | Test and Holm adjusted p | Effect size (`Hedges' g` / `rank-biserial`) | Interpretation |
|---|---:|---|---|---:|---:|---|---:|---|
| `http` | 1 | `requests_per_second` | `aiohttp` vs `fastapi` | -23.30 [-85.71, 39.12] | -5.09% | Mann-Whitney U=0.0; `p=0.333`, `p_holm=1.000` | g=-0.92 / r=-1.00 | Статистически неразличимо при n=2; широкий ДИ пересекает 0 |
| `http` | 1 | `requests_per_second` | `aiohttp` vs `sanic` | -45.33 [-298.33, 207.67] | -9.45% | Mann-Whitney U=0.0; `p=0.333`, `p_holm=1.000` | g=-0.83 / r=-1.00 | Статистически неразличимо при n=2; высокий разброс Sanic |
| `http` | 1 | `requests_per_second` | `fastapi` vs `sanic` | -22.03 [-279.54, 235.47] | -4.59% | Mann-Whitney U=1.0; `p=0.667`, `p_holm=1.000` | g=-0.40 / r=-0.50 | Статистически неразличимо при n=2 |
| `http` | 1 | `p95_latency_ms` | `aiohttp` vs `fastapi` | +0.16 [-0.81, 1.13] | +4.98% | Mann-Whitney U=3.0; `p=0.667`, `p_holm=1.000` | g=+0.45 / r=+0.50 | Различие <0.2 мс, статистически неразличимо |
| `http` | 1 | `p95_latency_ms` | `aiohttp` vs `sanic` | +0.43 [-0.67, 1.52] | +14.42% | Mann-Whitney U=4.0; `p=0.333`, `p_holm=1.000` | g=+0.97 / r=+1.00 | Различие ~0.43 мс, статистически неразличимо при n=2 |
| `http` | 1 | `p95_latency_ms` | `fastapi` vs `sanic` | +0.27 [-0.90, 1.43] | +9.00% | Mann-Whitney U=3.0; `p=0.667`, `p_holm=1.000` | g=+0.69 / r=+0.50 | Различие ~0.27 мс, статистически неразличимо при n=2 |
| `http` | 1 | `p99_latency_ms` | `aiohttp` vs `fastapi` | +0.70 [-7.42, 8.82] | +12.10% | Mann-Whitney U=3.0; `p=0.667`, `p_holm=1.000` | g=+0.51 / r=+0.50 | Незначимо, высокий разброс в хвосте |
| `http` | 1 | `p99_latency_ms` | `aiohttp` vs `sanic` | +0.55 [-3.98, 5.08] | +9.15% | Mann-Whitney U=3.0; `p=0.667`, `p_holm=1.000` | g=+0.30 / r=+0.50 | Незначимо |
| `http` | 1 | `p99_latency_ms` | `fastapi` vs `sanic` | -0.16 [-7.44, 7.12] | -2.63% | Mann-Whitney U=2.0; `p=1.000`, `p_holm=1.000` | g=-0.12 / r=0.00 | Практически идентично при n=2 |
| `http` | 1 | `mean_cpu_percent` | `aiohttp` vs `fastapi` | -2.97 [-35.66, 29.72] | -6.21% | Mann-Whitney U=1.0; `p=0.667`, `p_holm=1.000` | g=-0.39 / r=-0.50 | Незначимо; ДИ пересекает 0 |
| `http` | 1 | `mean_cpu_percent` | `aiohttp` vs `sanic` | +0.82 [-34.53, 36.17] | +1.87% | Mann-Whitney U=2.0; `p=1.000`, `p_holm=1.000` | g=+0.11 / r=0.00 | Незначимо |
| `http` | 1 | `mean_cpu_percent` | `fastapi` vs `sanic` | +3.79 [-5.24, 12.82] | +8.61% | Mann-Whitney U=4.0; `p=0.333`, `p_holm=1.000` | g=+1.05 / r=+1.00 | Незначимо при n=2 |
| `http` | 1 | `mean_memory_mib` | `aiohttp` vs `fastapi` | +1.42 [-7.75, 10.60] | +3.73% | Mann-Whitney U=4.0; `p=0.333`, `p_holm=1.000` | g=+0.89 / r=+1.00 | Близкие значения (~38–40 MiB) |
| `http` | 1 | `mean_memory_mib` | `aiohttp` vs `sanic` | -72.28 [-78.19, -66.38] | -64.61% | Mann-Whitney U=0.0; `p=0.333`, `p_holm=1.000` | g=-40.91 / r=-1.00 | Устойчивый практический разрыв (~72 MiB), ДИ не пересекает 0; `p_holm=1.0` из-за n=2 |
| `http` | 1 | `mean_memory_mib` | `fastapi` vs `sanic` | -73.71 [-77.26, -70.16] | -65.88% | Mann-Whitney U=0.0; `p=0.333`, `p_holm=1.000` | g=-80.74 / r=-1.00 | Устойчивый практический разрыв (~74 MiB), ДИ не пересекает 0; `p_holm=1.0` из-за n=2 |

## Resource consumption

- **Application container CPU:** При `VU=1` и нагрузке `http` среднее потребление CPU (в шкале Docker `CPU %`, лимит `2.0` CPU = 200%) составило `44.85%` (aiohttp), `47.82%` (fastapi) и `44.03%` (sanic). Разница между фреймворками статистически не подтверждена.
- **Application container memory:** Наблюдается наиболее выраженный контраст пилотных данных: Sanic потребляет в среднем `111.88 MiB` (`max 121.9–123.1 MiB`), тогда как FastAPI — `38.17 MiB` (`max 49.1–49.2 MiB`), а aiohttp — `39.59 MiB` (`max 47.5–50.3 MiB`), то есть базовый footprint Sanic примерно в `2.83–2.93×` выше при идентичном ограничении памяти `1 GiB`.
- **PostgreSQL container:** Хотя нагрузка `database` ещё не запускалась, контейнер БД работал в фоне (состояние пула соединений при старте). Его среднее потребление памяти стабильно составляло `27.48–27.64 MiB`, а CPU — `2.44–4.57%`.
- **Host & k6:** Средняя загрузка CPU хоста варьировала от `43.4%` до `57.7%` (пик до `92.3%` в одном запуске aiohttp). Значения CPU процесса `k6.exe` зафиксировались как `0.0%` во всех 6 запусках (вероятно, особенность `psutil` при сэмплировании `k6.exe` на Windows — подлежит проверке перед основной кампанией).

## Research questions and hypotheses

- **RQ1 (workload differences):** **Нельзя ответить на текущем этапе.** Измерена только 1 из 5 нагрузок (`http`).
- **RQ2 (concurrency scaling):** **Нельзя ответить на текущем этапе.** Измерен только минимальный уровень `VU=1` (0 ошибок во всех 6 запусках).
- **RQ3 (performance vs. resource trade-offs):** **Предварительно частично освещён.** На срезе `http` / `VU=1` Sanic имеет немного более высокий средний RPS (`479.68` vs `457.65` и `434.35`), но при этом потребляет ~`111.88 MiB` RAM против `38.17–39.59 MiB` у FastAPI и aiohttp.
- **H1 (rankings vary across workloads):** **Inconclusive** (нет данных по `json`, `io_bound`, `database`, `cpu_bound`).
- **H2 (concurrency affects frameworks differently):** **Inconclusive** (нет данных по `VU=10, 50, 100, 200`).
- **H3 (higher throughput does not imply lower resource use):** **Предварительно согласуется (inconclusive до полного прогона)** — в пилоте `http` / `VU=1` более высокий средний RPS Sanic сопровождается почти трёхкратно более высоким потреблением RAM (при этом различие по RPS статистически не подтверждено при `n=2`).

## Limitations and reproducibility

- **Неполная матрица (6/375 запусков, 3/375 уникальных ключей задач)** и недостаточная статистическая мощность (`n=2`, все `p_holm = 1.0`).
- **Различия серверных стеков:** сравниваются документированные связки (FastAPI+Uvicorn vs нативные серверы aiohttp и Sanic), а не изолированные фреймворки.
- **Окружение Windows 11 + Docker Desktop (WSL2):** сетевой и cgroups-слой WSL2 отличается от нативного Linux.
- **Незафиксированное рабочее дерево (`git_worktree_clean: false`)** в части пилотных запусков и `0.0%` по метрике CPU k6.
- **Архив данных:** сырые записи находятся в `results/raw/` и `results/failed/`, агрегированные таблицы — в `results/processed/`.

## Figures

Семь графиков сгенерированы `analysis/plots.py` в `results/figures/` (PNG, PDF, SVG) на текущем срезе (`http`, `VU=1`, `n=2`):

1. `results/figures/throughput_vs_concurrency`
2. `results/figures/p95_latency_vs_concurrency`
3. `results/figures/p99_latency_vs_concurrency`
4. `results/figures/cpu_utilization_comparison`
5. `results/figures/memory_consumption_comparison`
6. `results/figures/framework_performance_by_workload`
7. `results/figures/throughput_latency_tradeoff`
