"""Flatten completed run summaries and calculate run-level statistics."""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from analysis.statistics import compare_frameworks, summarize_runs

RUN_COLUMNS = [
    "experiment_id",
    "timestamp_utc",
    "framework",
    "workload",
    "concurrency_vus",
    "repetition",
    "total_requests",
    "successful_requests",
    "failed_requests",
    "http_failed_rate",
    "requests_per_second",
    "mean_latency_ms",
    "median_latency_ms",
    "p95_latency_ms",
    "p99_latency_ms",
    "p99_source",
    "mean_cpu_percent",
    "mean_memory_mib",
    "max_memory_mib",
    "mean_database_cpu_percent",
    "mean_database_memory_mib",
    "host_mean_cpu_percent",
    "host_max_cpu_percent",
    "load_generator_mean_cpu_percent",
    "load_generator_max_cpu_percent",
    "load_generator_saturation_suspected",
]
FAILURE_COLUMNS = [
    "experiment_id",
    "status",
    "framework",
    "workload",
    "concurrency_vus",
    "repetition",
    "failure_reason",
    "summary_source",
    "total_requests",
    "successful_requests",
    "failed_requests",
    "http_failed_rate",
    "requests_per_second",
    "p95_latency_ms",
    "p99_latency_ms",
]


def read_resource_summary(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    frame = pd.read_csv(path)
    if frame.empty:
        return {"resource_sample_count": 0}
    result: dict[str, Any] = {"resource_sample_count": int(len(frame))}
    if "app_docker_cpu_percent" in frame:
        result["mean_cpu_percent"] = float(frame["app_docker_cpu_percent"].mean())
    if "app_memory_bytes" in frame:
        result["mean_memory_mib"] = float(frame["app_memory_bytes"].mean() / (1024**2))
        result["max_memory_mib"] = float(frame["app_memory_bytes"].max() / (1024**2))
    if "database_docker_cpu_percent" in frame:
        result["mean_database_cpu_percent"] = float(frame["database_docker_cpu_percent"].mean())
    if "database_memory_bytes" in frame:
        result["mean_database_memory_mib"] = float(frame["database_memory_bytes"].mean() / (1024**2))
    if "host_cpu_percent" in frame:
        result["host_mean_cpu_percent"] = float(frame["host_cpu_percent"].mean())
        result["host_max_cpu_percent"] = float(frame["host_cpu_percent"].max())
    if "load_generator_cpu_percent" in frame:
        load_cpu = frame["load_generator_cpu_percent"].dropna()
        if not load_cpu.empty:
            result["load_generator_mean_cpu_percent"] = float(load_cpu.mean())
            result["load_generator_max_cpu_percent"] = float(load_cpu.max())
    return result


def read_k6_metric(summary: dict[str, Any], name: str, *, required: bool = True) -> dict[str, Any]:
    metrics = summary.get("metrics", {})
    metric = metrics.get(name) if isinstance(metrics, dict) else None
    if not isinstance(metric, dict):
        if required:
            raise KeyError(f"k6 summary is missing metric {name!r}")
        return {}
    values = metric.get("values")
    return values if isinstance(values, dict) else metric


def percentile_from_k6_raw(path: Path, metric_name: str, percentile: float) -> float | None:
    if not path.is_file():
        return None
    samples: list[float] = []
    with path.open(encoding="utf-8") as source:
        for line in source:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") != "Point" or event.get("metric") != metric_name:
                continue
            value = event.get("data", {}).get("value")
            if isinstance(value, (int, float)) and np.isfinite(value):
                samples.append(float(value))
    if not samples:
        return None
    return float(np.percentile(np.asarray(samples), percentile, method="linear"))


def collect_results(results_root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, str]]]:
    run_rows: list[dict[str, Any]] = []
    failed_rows: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for base in (results_root / "raw", results_root / "failed"):
        if not base.exists():
            continue
        for metadata_path in sorted(base.glob("experiment_*/metadata.json")):
            try:
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                status = metadata.get("status", "unknown")
                if status != "completed":
                    failed_row = {
                        "experiment_id": metadata.get("experiment_id", metadata_path.parent.name),
                        "status": status,
                        "framework": metadata.get("framework"),
                        "workload": metadata.get("workload"),
                        "concurrency_vus": metadata.get("concurrency_vus"),
                        "repetition": metadata.get("repetition"),
                        "failure_reason": metadata.get("failure_reason"),
                        "summary_source": "none",
                    }
                    measurement_path = metadata_path.parent / "k6_summary.json"
                    warmup_path = metadata_path.parent / "warmup_summary.json"
                    if measurement_path.exists():
                        failed_row.update(read_k6_summary(measurement_path))
                        failed_row["summary_source"] = "measurement"
                    elif warmup_path.exists():
                        failed_row.update(read_k6_summary(warmup_path))
                        failed_row["summary_source"] = "warmup"
                    failed_rows.append(failed_row)
                    continue
                summary = json.loads((metadata_path.parent / "k6_summary.json").read_text(encoding="utf-8"))
                request_values = read_k6_metric(summary, "http_reqs")
                duration_values = read_k6_metric(summary, "http_req_duration")
                check_values = read_k6_metric(summary, "checks")
                http_failed = read_k6_metric(summary, "http_req_failed")
                p99_latency = duration_values.get("p(99)")
                p99_source = "k6_summary"
                if p99_latency is None:
                    p99_latency = percentile_from_k6_raw(
                        metadata_path.parent / "k6_raw.json", "http_req_duration", 99
                    )
                    p99_source = "k6_raw_empirical_linear"
                if p99_latency is None:
                    raise KeyError("p99 is missing from the k6 summary and raw request samples")
                row: dict[str, Any] = {
                    "experiment_id": metadata.get("experiment_id", metadata_path.parent.name),
                    "timestamp_utc": metadata.get("timestamp_utc"),
                    "framework": metadata["framework"],
                    "workload": metadata["workload"],
                    "concurrency_vus": int(metadata["concurrency_vus"]),
                    "repetition": int(metadata["repetition"]),
                    "total_requests": int(request_values["count"]),
                    "successful_requests": int(check_values["passes"]),
                    "failed_requests": int(request_values["count"] - check_values["passes"]),
                    "http_failed_rate": float(http_failed.get("rate", http_failed.get("value", 0.0))),
                    "requests_per_second": float(request_values["rate"]),
                    "mean_latency_ms": float(duration_values["avg"]),
                    "median_latency_ms": float(duration_values["med"]),
                    "p95_latency_ms": float(duration_values["p(95)"]),
                    "p99_latency_ms": float(p99_latency),
                    "p99_source": p99_source,
                }
                row.update(read_resource_summary(metadata_path.parent / "resource_metrics.csv"))
                row["load_generator_saturation_suspected"] = bool(
                    metadata.get("load_generator_saturation_suspected", False)
                )
                run_rows.append(row)
            except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                errors.append(
                    {
                        "experiment_id": metadata_path.parent.name,
                        "error": f"{type(exc).__name__}: {exc}",
                        "traceback": traceback.format_exc(),
                    }
                )
    return run_rows, failed_rows, errors


def read_k6_summary(path: Path) -> dict[str, Any]:
    summary = json.loads(path.read_text(encoding="utf-8"))
    request_values = read_k6_metric(summary, "http_reqs", required=False)
    duration_values = read_k6_metric(summary, "http_req_duration", required=False)
    check_values = read_k6_metric(summary, "checks", required=False)
    http_failed = read_k6_metric(summary, "http_req_failed", required=False)
    result: dict[str, Any] = {}
    total = request_values.get("count")
    passed = check_values.get("passes")
    if total is not None:
        result["total_requests"] = int(total)
    if passed is not None:
        result["successful_requests"] = int(passed)
    if total is not None and passed is not None:
        result["failed_requests"] = max(
            int(total) - int(passed), int(check_values.get("fails", 0))
        )
    failed_rate = http_failed.get("rate", http_failed.get("value"))
    if failed_rate is not None:
        result["http_failed_rate"] = float(failed_rate)
    if "rate" in request_values:
        result["requests_per_second"] = float(request_values["rate"])
    if "p(95)" in duration_values:
        result["p95_latency_ms"] = float(duration_values["p(95)"])
    if "p(99)" in duration_values:
        result["p99_latency_ms"] = float(duration_values["p(99)"])
    return result


def write_csv(path: Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False)


def analyze(results_root: Path) -> dict[str, int]:
    processed_root = results_root / "processed"
    run_rows, failed_rows, errors = collect_results(results_root)
    metrics_frame = pd.DataFrame(run_rows, columns=RUN_COLUMNS)
    descriptive = summarize_runs(metrics_frame)
    pairwise = compare_frameworks(metrics_frame)
    write_csv(processed_root / "run_metrics.csv", run_rows, RUN_COLUMNS)
    write_csv(processed_root / "descriptive_statistics.csv", descriptive.to_dict("records"), list(descriptive.columns))
    write_csv(processed_root / "pairwise_tests.csv", pairwise.to_dict("records"), list(pairwise.columns))
    write_csv(processed_root / "failed_experiments.csv", failed_rows, FAILURE_COLUMNS)
    write_csv(processed_root / "analysis_errors.csv", errors, ["experiment_id", "error", "traceback"])
    return {"completed_runs": len(run_rows), "failed_or_incomplete_runs": len(failed_rows), "analysis_errors": len(errors)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-root", type=Path, default=Path("results"))
    arguments = parser.parse_args(argv)
    counts = analyze(arguments.results_root)
    print(json.dumps(counts, sort_keys=True))
    if counts["completed_runs"] == 0:
        print("No completed experimental measurements were found; empty machine-readable tables were written.")
    return 1 if counts["analysis_errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
