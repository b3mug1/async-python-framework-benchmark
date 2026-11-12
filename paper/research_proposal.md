# Research Proposal

## Title

**Performance Evaluation of Asynchronous Python Web Frameworks Under Different Workloads**

## Aim and problem statement

This study will measure how FastAPI, aiohttp, and Sanic behave under matched HTTP, JSON validation, simulated asynchronous I/O, PostgreSQL lookup, and synchronous CPU workloads. Performance figures published for web frameworks are difficult to compare when they use different hardware, server configurations, payloads, database drivers, load generators, or measurement procedures. This project defines a reproducible local protocol that makes those choices explicit and preserves failed as well as completed runs.

The primary comparison is between documented deployments of each framework with one worker and equivalent container resource limits. It does not claim to isolate framework code from the server that normally hosts it: FastAPI uses Uvicorn, aiohttp uses its native `web.run_app` server, and Sanic uses its native server. That deployment-stack boundary is a threat to construct validity and will be reported with any findings.

## Research questions

- **RQ1:** How does measured performance differ across HTTP, JSON, I/O-bound, database, and CPU-bound workloads?
- **RQ2:** How do throughput, client-observed request latency, and errors change as closed-loop virtual-user concurrency increases?
- **RQ3:** How do application-container CPU and memory use relate to throughput and tail latency?

## Hypotheses

- **H1:** Relative framework rankings vary across workload categories.
- **H2:** Increasing concurrency affects throughput and tail latency differently across frameworks.
- **H3:** Higher throughput does not necessarily imply lower resource consumption.

These are hypotheses, not findings. No framework is assumed to be faster before measurements are collected.

## Method

The three services share request schemas, workload functions, JSON encoding, database access code, PostgreSQL data, and pool-size settings. The primary experiment uses CPython 3.12 in version-pinned containers, one application worker, a two-CPU and one-GiB application limit, and one PostgreSQL container with a fixed generated table and primary-key lookup. Applications are run one at a time. The host runs k6 so that the load generator is not placed inside the measured application container.

The workload is closed-loop: a fixed number of k6 virtual users issue another request after each prior request completes. A virtual-user level is not a fixed request arrival rate. Each run performs a warm-up and a separately reported measurement phase. Workload, framework, concurrency, and repetition combinations are shuffled from a recorded seed. Five repetitions are the initial design value; pilot results should be used to assess run variability, resource saturation, and whether that value is adequate before a full campaign.

Each run records the k6 summary and sample stream, Docker CPU/memory samples for the app and database containers, host CPU and memory samples, k6 process CPU and resident memory, environment versions, machine metadata, configuration, source revision where available, and outcome status. Failed or interrupted attempts are retained separately. No result is substituted when collection fails.

## Analysis plan

The independent experimental repetition is the inferential unit. Individual HTTP requests within a run are used by k6 to calculate that run's throughput and latency distributions, but they are not treated as independent repetitions in framework-level tests. The analysis reports run-level mean, median, standard deviation, and t-based 95% confidence intervals. Pairwise comparisons use independent-run summaries; the script uses Welch's two-sample test when both groups have at least five repetitions and their Shapiro-Wilk checks do not reject normality, otherwise it uses a two-sided Mann-Whitney U test. Holm adjustment is applied within workload, concurrency, and metric families. Hedges' g and rank-biserial correlation are reported as corresponding effect-size measures. These tests are exploratory when repetitions are few; p-values alone will not support a performance claim.

No outlier is removed automatically. Runs with possible load-generator or host CPU saturation receive a recorded quality flag and remain in raw data. Any sensitivity analysis or exclusion must be predeclared and reported alongside the full data.

## Expected contributions

The expected contribution is an executable protocol, equivalent endpoint implementations, raw machine-readable run records, and analysis/visualization tooling that can support a later empirical comparison. These are expected artifacts, not measured scientific findings. The project does not contain or imply benchmark outcomes before a real experiment is run.

## Ethics and limitations

This is a local, non-user-data experiment against a reproducibly generated database. The runner records unsuccessful experiments rather than hiding them. Results will be limited to the named hardware, software versions, server choices, workload sizes, and closed-loop design. Findings should not be generalized to every deployment, operating system, database, server, or traffic-arrival pattern.
