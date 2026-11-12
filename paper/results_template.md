# Results Template

> Replace bracketed fields only with measurements from preserved completed runs. Do not treat the empty cells as zero. Report failed/interrupted runs and quality flags; do not fill missing measurements with estimates.

## Experimental environment

- Date/time window: `[recorded campaign timestamps]`
- Operating system and kernel: `[from metadata]`
- CPU model and logical/physical core counts: `[from metadata]`
- RAM: `[from metadata]`
- Python and framework/server versions: `[from metadata]`
- Container CPU/memory limits: `[from metadata]`
- k6 version and host placement: `[from metadata]`
- Git commit: `[recorded commit or not available]`
- Randomization seed: `[recorded seed]`
- Warm-up / measurement duration / repetitions: `[configured values]`
- Failed or interrupted attempts: `[counts by status and reason]`
- Load-generator or host saturation flags: `[counts and affected task keys]`

## Protocol deviations

`[List all deviations, unavailable measurements, failed runs, changes after the pilot, and reasons. State whether any sensitivity analysis was predeclared.]`

## Descriptive performance results

Report throughput in requests/s and client-observed request-duration latency in ms. Each `n` is the number of independent completed runs, not the number of HTTP requests.

| Workload | Framework | VUs | Independent runs (n) | Throughput mean [95% CI] | P95 mean [95% CI] ms | P99 mean [95% CI] ms | App CPU mean [95% CI] % | App memory mean [95% CI] MiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `[actual workload]` | `[framework]` | `[VUs]` | `[n]` | `[measured]` | `[measured]` | `[measured]` | `[measured]` | `[measured]` |

## Pairwise comparisons

| Workload | VUs | Metric | Comparison and denominator | Difference [95% CI] | Relative difference | Test and adjusted p-value | Effect size | Interpretation |
|---|---:|---|---|---:|---:|---|---:|---|
| `[actual]` | `[actual]` | `[actual]` | `[actual]` | `[actual]` | `[actual]` | `[Welch or Mann-Whitney; Holm p]` | `[Hedges g / rank-biserial]` | `[uncertainty-aware statement]` |

## Resource consumption

`[Describe application-container CPU and memory. Report PostgreSQL-container resource use separately for the database workload. Include host and k6 resource levels and any saturation flags.]`

## Research questions and hypotheses

- **RQ1:** `[answer supported by actual workload comparisons and uncertainty]`
- **RQ2:** `[answer supported by the concurrency curves and error data]`
- **RQ3:** `[answer supported by matched throughput, CPU, and memory observations]`
- **H1:** `[supported / not supported / inconclusive, with evidence]`
- **H2:** `[supported / not supported / inconclusive, with evidence]`
- **H3:** `[supported / not supported / inconclusive, with evidence]`

## Limitations and reproducibility

`[State server-stack differences, machine-specific scope, closed-loop limitation, repetition count/power, failed runs, saturation, cache state, and any missing instrumentation. Link the raw result archive and exact source revision.]`

## Figures

Insert only generated figures from the measured results:

1. `throughput_vs_concurrency`
2. `p95_latency_vs_concurrency`
3. `p99_latency_vs_concurrency`
4. `cpu_utilization_comparison`
5. `memory_consumption_comparison`
6. `framework_performance_by_workload`
7. `throughput_latency_tradeoff`
