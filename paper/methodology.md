# Experimental Methodology

## Experimental factors and units

The framework factor has three levels: FastAPI, aiohttp, and Sanic. The workload factor has five levels: static HTTP response, nested JSON validation and response, asynchronous delay, indexed PostgreSQL lookup, and deterministic CPU loop. Concurrency is the configured number of k6 virtual users (1, 10, 50, 100, or 200). The initial design has five repetitions for each combination. One completed run is the independent observation used in statistical inference; request observations nested within a run are not independent experimental repetitions.

## Implementations and equivalence controls

All implementations call shared code for configuration, Pydantic schema validation, JSON response generation, delay, CPU calculation, PostgreSQL pool creation, and query execution. The JSON endpoint uses the common-validation mode in every framework: the request is decoded with the same JSON parser, validated by the same Pydantic model, and serialized with the same compact standard-library JSON encoder. Invalid JSON and schema errors receive the same response body and status. Request bodies are limited to one MiB.

The database endpoint issues the parameterized lookup `SELECT item_id, category, value FROM benchmark_items WHERE item_id = $1` with a fixed key. The initialized table contains 10,000 deterministic records and a primary-key index. Each application uses the same asyncpg version, pool minimum and maximum, command timeout, and PostgreSQL instance. The pool settings do not imply that every benchmark concurrency level has a separate connection per virtual user.

The I/O endpoint awaits `asyncio.sleep` with a default delay of 50 ms. The CPU endpoint synchronously executes the same fixed integer recurrence and hash in each event loop. This deliberate synchronous CPU workload can block an event loop; it is not modeled as asynchronous I/O. A CPU-bound result therefore describes this single-worker deployment and algorithm, not a general CPU-parallel execution strategy.

## Deployment and controls

The reference containers use CPython 3.12.16. FastAPI runs on Uvicorn, aiohttp uses `aiohttp.web.run_app`, and Sanic uses its native server. Each has one worker, no reload, and access logging disabled. The app container limit is two CPUs and one GiB of memory. PostgreSQL has the same limits and is held constant during a campaign. The database is reset from the checked-in SQL before each campaign. Only one framework container is started during a measurement. The other framework containers are stopped before the next task.

These settings match the requested common Python version, worker count, resource ceilings, data, query, pool settings, and host. The HTTP server/event-loop integrations still differ, so the primary estimand is deployment-stack performance rather than framework-only overhead. A future secondary study could run Sanic through Uvicorn and compare alternative supported server configurations as a separate factor. It should not be silently mixed into the primary comparison.

The host runs k6 to avoid consuming the app container's CPU and memory budget. This makes load-generator saturation and host contention material threats to validity. The resource sampler records host CPU and memory, k6 process CPU normalized to host logical CPU capacity, and k6 resident memory, alongside Docker CPU and memory for both the app and database. Runs that exceed configured saturation thresholds are flagged; they are not silently removed. The current sampler does not measure NIC utilization, disk latency, or per-process database CPU inside PostgreSQL.

## Procedure

1. Validate the Python, Docker Engine, Compose, k6, and analysis dependencies.
2. Start the Compose PostgreSQL service, wait for readiness, and recreate the deterministic table and index.
3. Generate the full task matrix or the pilot matrix. Shuffle the tasks using the configured seed and record the seed and execution position.
4. Build and start exactly one selected application deployment.
5. Poll `/health` until it returns the expected 200 JSON response or the configured timeout expires.
6. Run k6 warm-up at the same workload and virtual-user count as the measurement.
7. If warm-up produced no request or any failed check/request, mark the attempt failed and retain it.
8. Start Docker, host, database, and load-generator resource sampling; then run k6 for the configured measurement duration.
9. Save the k6 summary and sample stream, raw resource CSV, execution log, and metadata. A measurement with missing requests or failed checks is retained as a failed attempt.
10. Stop the application, preserve the outcome, and proceed to the next randomized task. Stop PostgreSQL after the campaign.

The default warm-up, measurement duration, and repetitions are preliminary values. A pilot must establish whether each workload reaches a stable measurement window, whether the k6 process or host approaches saturation, and whether run-to-run variation makes five repetitions adequate. A failed pilot is evidence that the protocol or environment needs adjustment, not a result to omit.

## Measures

The k6 summary provides total requests, passing checks, failed checks, HTTP failure rate, requests per second, mean and median `http_req_duration`, and the 95th and 99th percentiles. The request-duration metric is the client's HTTP request timing metric; it is not server-only handler time and is not the total time spent by a virtual user including scheduling or think time. The scripts issue requests without an added sleep, so they implement a closed-loop workload. VUs must not be reported as a fixed arrival-rate target.

Docker CPU percentage and memory-used bytes are sampled for the application and PostgreSQL containers. The application CPU figure is the primary framework resource measure; database resource use is retained to contextualize the database workload. Host CPU/memory and k6 CPU/RSS samples help identify generator or host saturation. Sampling is approximate and its interval and Docker engine interpretation must be reported.

## Randomization, repetitions, and data preservation

The runner shuffles the complete configured task list with a recorded seed. The order is reproducible for the same matrix and seed. Each attempt receives a unique ID and a task signature. Resume mode skips only successful results with the same task signature; retries receive a new ID. Existing result folders are never overwritten. A stale `running` record is moved to the interrupted-results directory on the next runner start.

Completed attempts are written under `results/raw/`; failed and interrupted attempts are written under `results/failed/`. Raw k6 output, resource samples, metadata, and logs are retained. Analysis writes derived CSV files separately. It does not modify raw results or automatically exclude outliers.

## Statistical analysis

For each workload, concurrency, and framework, the analysis calculates the mean, median, sample standard deviation, and a two-sided 95% t confidence interval across independent repetitions. Relative performance differences use the run-level means and state the denominator. Pairwise inference uses Welch's independent-samples t-test only when each side has at least five independent runs and neither Shapiro-Wilk test rejects normality at 0.05; otherwise it uses a two-sided Mann-Whitney U test. Welch-Satterthwaite intervals for mean differences, Hedges' g, and rank-biserial correlation are included as appropriate. Holm correction is applied within each workload/concurrency/metric family.

The normality test has low power with a small number of runs. The initial five repetitions may be insufficient for confirmatory inference. Statistical significance is not claimed automatically; effect estimates, uncertainty, raw run counts, flagged runs, and distribution plots should be reported. If assumptions are not credible, report descriptive estimates and plan an adequately powered follow-up rather than overinterpreting p-values.

## Threats to validity

- **Construct validity:** native server stacks differ, and the CPU loop blocks the single event loop by design.
- **Internal validity:** host background activity, database cache state, Docker scheduling, and resource sampling can affect measurements.
- **Load-generator validity:** k6 CPU, memory, JSON sample writing, network limits, or host saturation can bound observed throughput.
- **External validity:** results apply to the recorded versions, hardware, OS, container limits, pool size, request shapes, algorithm, dataset, and closed-loop workload.
- **Statistical conclusion validity:** five repetitions may yield wide intervals and weak normality checks; per-request samples cannot replace independent run repetitions.

Every paper table and figure must be generated from actual completed run files. No demonstration or placeholder measurement is included in the result directories.
