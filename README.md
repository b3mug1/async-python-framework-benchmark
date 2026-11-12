# Async Python Framework Benchmark

An experimental framework for evaluating FastAPI, aiohttp, and Sanic under matched HTTP, JSON, asynchronous I/O, PostgreSQL, and CPU workloads. The project keeps application code, raw results, analysis, and paper templates separate so measured findings can be reproduced and audited.

**No benchmark measurements or framework rankings are included.** The checked-in results directories contain only `.gitkeep` files until a real experiment is run.

## Research questions

- **RQ1:** How does performance differ across HTTP, JSON, I/O-bound, database, and CPU-bound workloads?
- **RQ2:** How does closed-loop virtual-user concurrency affect throughput, client-observed latency, and errors?
- **RQ3:** What trade-offs exist between performance and CPU/memory use?

Hypotheses H1–H3 and the research proposal are in [paper/research_proposal.md](paper/research_proposal.md). The protocol and limitations are detailed in [paper/methodology.md](paper/methodology.md).

## Design summary

- The three services share Pydantic validation, JSON encoding, delay and CPU workloads, asyncpg pool setup, and the indexed database query.
- All containers use CPython 3.12.16. The primary deployments use FastAPI/Uvicorn, aiohttp's native server, and Sanic's native server. The server stacks differ, so the primary comparison measures these documented deployment stacks rather than isolating framework internals.
- Each application and PostgreSQL container receives a two-CPU and one-GiB limit. Applications use one worker. PostgreSQL is initialized with 10,000 deterministic rows and a primary-key lookup.
- k6 runs on the host. Its `constant-vus` executor is closed-loop; VUs are concurrency levels, not fixed request rates. The runner samples app and database Docker resources, host CPU/memory, and k6 process CPU/RSS.
- The initial full matrix is 3 frameworks × 5 workloads × 5 concurrency levels × 5 independent repetitions = 375 measurement runs. Pilot findings should be used to assess warm-up, saturation, and whether five repetitions are adequate.
- Completed raw results are kept under `results/raw/`; failed and interrupted attempts are kept under `results/failed/`. Resume mode does not overwrite existing result folders.

## Version pins

The Docker images and direct Python dependencies are version-pinned. Framework pins are FastAPI 0.162.4, aiohttp 3.14.5, Sanic 25.12.1, asyncpg 0.32.0, Pydantic 2.14.3, and Uvicorn 0.54.0. These exact values and observed in-container versions are recorded in the source files and experiment metadata. The chosen framework releases declare support for Python 3.12 in their package metadata ([FastAPI](https://pypi.org/project/fastapi/), [aiohttp](https://pypi.org/project/aiohttp/), [Sanic](https://pypi.org/project/sanic/), [asyncpg](https://pypi.org/project/asyncpg/), [Pydantic](https://pypi.org/project/pydantic/), [Uvicorn](https://pypi.org/project/uvicorn/)). The measured Python image is [`python:3.12.16-slim-bookworm`](https://hub.docker.com/_/python/tags?name=3.12.16-slim-bookworm); PostgreSQL uses [`postgres:17.11-alpine3.23`](https://hub.docker.com/_/postgres/tags?name=17.11-alpine3.23).

`requirements.txt` and `requirements-dev.txt` pin direct distributions, but a study run requires the complete transitive `uv.lock` and the runtime export used by the containers. Neither could be generated in this workspace because Python and uv are unavailable. The setup script creates and checks both artifacts with uv; commit them with the source revision used for measurements.

```powershell
py -3.12 scripts/lock_dependencies.py
```

The script runs `uv lock --python 3.12`, verifies it with `uv lock --check`, and exports the runtime-only set to `requirements-runtime.lock.txt`. All three Dockerfiles install that exported set. The experiment runner refuses to start measurement tasks if either lock artifact is absent.

## Prerequisites

- CPython 3.12.x for the runner, tests, and analysis. The measured applications use the exact 3.12.16 Docker image.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) for resolving the lock and creating the locked local environment.
- Docker Desktop / Docker Engine with Compose v2 and a running Linux container backend.
- k6 installed on the host. The runner records the installed k6 version.
- Git is recommended so each experiment can record a source commit.

The current authoring environment did not have a Python interpreter, k6, or a running Docker Engine. Therefore tests, image builds, Compose runtime, and a pilot have **not** been verified from this workspace. `docker compose config` is a static configuration check only and does not establish runtime availability.

## Installation

From this repository directory in PowerShell, prepare the transitive lock and runtime export, then sync the locked development environment:

```powershell
Copy-Item .env.example .env
py -3.12 --version
py -3.12 scripts/lock_dependencies.py
py -3.12 scripts/setup.py
```

`scripts/setup.py` runs `uv sync --locked`, which creates `.venv` and installs runtime plus development dependencies from `uv.lock`. If the Python launcher does not know a 3.12 interpreter, install CPython 3.12.x first. The runtime export is also required for Docker image builds.

Install k6 using the instructions for your operating system from the [official k6 documentation](https://grafana.com/docs/k6/latest/set-up/install-k6/). Start Docker Desktop and wait until the Engine is running. Then check prerequisites:

```powershell
.\.venv\Scripts\python.exe scripts/validate_environment.py
```

The validator checks Python imports, Docker Engine, Compose, and k6. It requires uv only when the lock artifacts still need to be generated.

## Launch one framework manually

Only launch one app profile at a time because all three publish the same host port.

```powershell
docker compose up -d db
docker compose --profile fastapi up -d --build fastapi
Invoke-RestMethod http://127.0.0.1:8000/health
```

Switch the profile and service to `aiohttp` or `sanic` for those implementations. Stop the active app and database when finished:

```powershell
docker compose --profile fastapi stop fastapi
docker compose stop db
```

PostgreSQL data is stored in the named `benchmark-postgres` volume. The experiment runner drops and recreates the benchmark table at the start of each campaign; normal `docker compose stop` keeps the volume.

The seeded lookup targets primary-key value 42. Inspect the query plan after database initialization with:

```powershell
docker compose exec db psql -U benchmark -d benchmark -c "EXPLAIN (ANALYZE, BUFFERS) SELECT item_id, category, value FROM benchmark_items WHERE item_id = 42"
```

Record the plan and database image/version with any publication artifact. The runner's benchmark endpoint uses a parameterized query; this command is only for methodology inspection and is not issued during measured requests.

## Run tests

Tests need no production database or external service. The database endpoint is checked in its explicit no-database state, while the query itself is tested against a small fake async pool.

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp test-tmp -p no:cacheprovider
```

The tests cover required routes, equivalent JSON and error responses, schema rejection, CPU determinism, concurrent non-blocking I/O, parameterized query behavior, runner configuration, failure recording, and result-folder uniqueness. Tests have not yet been executed in the current environment.

## Run a pilot

First validate the planned task count and configuration:

```powershell
.\.venv\Scripts\python.exe -m experiments.runner --dry-run
```

Then run a pilot across the three frameworks using the lowest configured concurrency, the HTTP workload, one repetition, a 15-second warm-up, and a 60-second measurement:

```powershell
.\.venv\Scripts\python.exe -m experiments.runner --pilot
```

The runner starts the PostgreSQL service, resets the seed dataset, starts one framework, waits for `/health`, runs warm-up and measurement, records k6 and resource data, stops the app, and then moves to the next randomized framework order. The pilot does not test all workloads or concurrency levels. Review failures, quality flags, k6 CPU/RSS, host CPU, and run duration before changing the protocol or launching the full matrix.

To resume the configured experiment campaign without rerunning completed tasks with the same task signature:

```powershell
.\.venv\Scripts\python.exe -m experiments.runner --resume
```

To run one enabled framework's full configured matrix, add for example `--framework aiohttp`. Change durations, repetitions, concurrency, or thresholds in [experiments/experiment_config.yaml](experiments/experiment_config.yaml); each change produces a different task signature. Do not overlap independent campaigns on the same machine.

## Results and analysis

Each completed `results/raw/experiment_<id>/` directory contains:

- `k6_summary.json`: total, passing/failed checks, throughput, and latency statistics.
- `k6_raw.json`: k6 sample stream; it can grow substantially and adds host disk activity.
- `warmup_summary.json`: separate warm-up summary.
- `resource_metrics.csv`: app/DB container, host, and load-generator resource samples.
- `metadata.json`: framework and dependency versions, Python and OS/hardware details, parameters, limits, seed, commit, outcome, and quality flags.
- `execution.log`: runner and k6 output.

Failed and interrupted attempts are preserved under `results/failed/`. Do not remove unfavorable results. Raw result directories are git-ignored; archive them with the exact source revision and environment used.

Flatten actual completed runs and calculate run-level statistics:

```powershell
.\.venv\Scripts\python.exe -m analysis.analyze --results-root results
```

Create seven PNG, PDF, and SVG figures from those processed results:

```powershell
.\.venv\Scripts\python.exe -m analysis.plots --metrics results/processed/run_metrics.csv --output results/figures
```

With no completed runs, the analysis writes empty tables and figures clearly labeled as having no measurements; it does not generate example data. Statistical inference uses independent run summaries, not individual HTTP requests. The script reports descriptive confidence intervals and exploratory pairwise tests; read [paper/methodology.md](paper/methodology.md) before interpreting results.

## Endpoint reference

| Endpoint | Behavior |
|---|---|
| `GET /health` | Small service-status JSON response |
| `GET /benchmark/http` | Shared static JSON response |
| `POST /benchmark/json` | Common Pydantic validation and deterministic structured response |
| `GET /benchmark/io` | Non-blocking `asyncio.sleep`, default 50 ms |
| `GET /benchmark/database` | Parameterized indexed lookup of fixed row 42 |
| `GET /benchmark/cpu` | Same synchronous deterministic integer loop and digest |

The CPU route intentionally performs synchronous work inside an async handler, which can block the single event loop. It measures that behavior and is not an asynchronous CPU algorithm. The database route returns 503 when no database pool is configured.

## Methodological boundaries

- k6 uses `constant-vus` with no added think-time sleep. Report the virtual-user count as closed-loop concurrency, not as a fixed arrival rate.
- k6 `http_req_duration` is client-observed HTTP request timing, not server-only handler time or the virtual user's complete scheduling interval.
- Native server stacks differ. Do not claim a framework-only causal effect from this primary deployment comparison.
- The sample stream and resource monitor add host-side work. Inspect the saturation flags and preserve them in analysis; no automatic outlier removal occurs.
- The default repetition count and durations are pilot settings, not a guarantee of statistical power.
- No performance conclusion is available until real runs are collected and reviewed.

## Repository layout

```text
apps/                 Three services and shared workload/database/schema code
benchmarks/           Five k6 scripts and closed-loop options
experiments/          YAML design, runner, metadata, resource sampler
analysis/             Run-level statistics, CSV processing, and figures
tests/                Framework equivalence and runner tests
database/             Deterministic PostgreSQL initialization SQL
results/raw/           Successful raw experiment records (git-ignored)
results/failed/        Failed and interrupted attempts (git-ignored)
results/processed/     Analysis CSV files (git-ignored)
results/figures/       PNG/PDF/SVG charts (git-ignored)
paper/                 Proposal, methodology, and empty results template
```
