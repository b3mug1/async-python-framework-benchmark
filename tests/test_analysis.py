from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from analysis.analyze import analyze, collect_results
from analysis.plots import generate_figures
from analysis.statistics import compare_frameworks, holm_adjust, summarize_runs
from tests.test_experiment_runner import flat_summary, summary


def test_statistics_use_independent_run_rows_as_units() -> None:
    # Small synthetic rows used only to test the analysis functions; never written as experiment results.
    rows = []
    for framework, values in (("fastapi", [10.0, 11.0, 9.0, 12.0, 10.5]), ("aiohttp", [8.0, 9.0, 8.5, 10.0, 9.5])):
        for repetition, value in enumerate(values, start=1):
            rows.append(
                {
                    "framework": framework,
                    "workload": "http",
                    "concurrency_vus": 1,
                    "repetition": repetition,
                    "requests_per_second": value,
                    "p95_latency_ms": 100 / value,
                    "p99_latency_ms": 120 / value,
                    "mean_cpu_percent": value / 2,
                    "mean_memory_mib": 25.0,
                }
            )
    frame = pd.DataFrame(rows)
    summary = summarize_runs(frame)
    comparisons = compare_frameworks(frame)
    throughput = summary[summary["metric"] == "requests_per_second"]
    assert set(throughput["n"]) == {5}
    assert len(comparisons[comparisons["metric"] == "requests_per_second"]) == 1
    assert comparisons.iloc[0]["test_method"] in {"Welch two-sample t-test", "Mann-Whitney U test"}
    assert comparisons.iloc[0]["n_first"] == comparisons.iloc[0]["n_second"] == 5


def test_holm_adjustment_preserves_order_and_monotonicity() -> None:
    assert holm_adjust([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]


def test_empty_analysis_and_figures_do_not_create_measurements(tmp_path: Path) -> None:
    results_root = tmp_path / "results"
    results_root.mkdir()
    counts = analyze(results_root)
    assert counts == {"completed_runs": 0, "failed_or_incomplete_runs": 0, "analysis_errors": 0}
    metrics_path = results_root / "processed" / "run_metrics.csv"
    assert len(pd.read_csv(metrics_path)) == 0
    output = results_root / "figures"
    assert generate_figures(metrics_path, output) == 0
    assert len(list(output.glob("*.png"))) == 7
    assert len(list(output.glob("*.pdf"))) == 7
    assert len(list(output.glob("*.svg"))) == 7


def test_failed_run_metrics_are_visible_without_entering_completed_analysis(tmp_path: Path) -> None:
    failed = tmp_path / "results" / "failed" / "experiment_failed"
    failed.mkdir(parents=True)
    (failed / "metadata.json").write_text(
        json.dumps(
            {
                "experiment_id": "experiment_failed",
                "status": "failed",
                "framework": "fastapi",
                "workload": "http",
                "concurrency_vus": 10,
                "repetition": 1,
                "failure_reason": "test fixture only",
            }
        ),
        encoding="utf-8",
    )
    (failed / "k6_summary.json").write_text(json.dumps(summary()), encoding="utf-8")
    counts = analyze(tmp_path / "results")
    failures = pd.read_csv(tmp_path / "results" / "processed" / "failed_experiments.csv")
    completed = pd.read_csv(tmp_path / "results" / "processed" / "run_metrics.csv")
    assert counts["failed_or_incomplete_runs"] == 1
    assert len(completed) == 0
    assert failures.loc[0, "summary_source"] == "measurement"
    assert failures.loc[0, "failed_requests"] == 0


def test_incomplete_failed_k6_summary_is_retained_without_analysis_error(tmp_path: Path) -> None:
    failed = tmp_path / "results" / "failed" / "experiment_partial"
    failed.mkdir(parents=True)
    (failed / "metadata.json").write_text(
        json.dumps(
            {
                "experiment_id": "experiment_partial",
                "status": "failed",
                "framework": "aiohttp",
                "workload": "http",
                "concurrency_vus": 1,
                "repetition": 1,
                "failure_reason": "test fixture only",
            }
        ),
        encoding="utf-8",
    )
    (failed / "warmup_summary.json").write_text(json.dumps({"metrics": {}}), encoding="utf-8")

    counts = analyze(tmp_path / "results")

    failures = pd.read_csv(tmp_path / "results" / "processed" / "failed_experiments.csv")
    assert counts == {"completed_runs": 0, "failed_or_incomplete_runs": 1, "analysis_errors": 0}
    assert failures.loc[0, "status"] == "failed"
    assert failures.loc[0, "summary_source"] == "warmup"
    assert pd.isna(failures.loc[0, "total_requests"])


def test_completed_analysis_reads_flat_k6_summary(tmp_path: Path) -> None:
    run = tmp_path / "results" / "raw" / "experiment_flat"
    run.mkdir(parents=True)
    (run / "metadata.json").write_text(
        json.dumps(
            {
                "experiment_id": "experiment_flat",
                "timestamp_utc": "2026-11-12T12:00:00+00:00",
                "status": "completed",
                "framework": "fastapi",
                "workload": "http",
                "concurrency_vus": 1,
                "repetition": 1,
            }
        ),
        encoding="utf-8",
    )
    (run / "k6_summary.json").write_text(json.dumps(flat_summary()), encoding="utf-8")

    completed, failed, errors = collect_results(tmp_path / "results")

    assert len(completed) == 1
    assert completed[0]["total_requests"] == 42
    assert completed[0]["successful_requests"] == 42
    assert completed[0]["http_failed_rate"] == 0.0
    assert completed[0]["p99_latency_ms"] == 25.0
    assert completed[0]["p99_source"] == "k6_summary"
    assert failed == []
    assert errors == []


def test_p99_can_be_derived_from_saved_raw_k6_points(tmp_path: Path) -> None:
    run = tmp_path / "results" / "raw" / "experiment_raw_p99"
    run.mkdir(parents=True)
    metadata = {
        "experiment_id": "experiment_raw_p99",
        "timestamp_utc": "2026-11-12T12:00:00+00:00",
        "status": "completed",
        "framework": "fastapi",
        "workload": "http",
        "concurrency_vus": 1,
        "repetition": 1,
    }
    (run / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    summary_without_p99 = flat_summary()
    del summary_without_p99["metrics"]["http_req_duration"]["p(99)"]
    (run / "k6_summary.json").write_text(json.dumps(summary_without_p99), encoding="utf-8")
    (run / "k6_raw.json").write_text(
        "".join(
            json.dumps(
                {
                    "type": "Point",
                    "metric": "http_req_duration",
                    "data": {"value": value},
                }
            )
            + "\n"
            for value in range(1, 101)
        ),
        encoding="utf-8",
    )

    completed, failed, errors = collect_results(tmp_path / "results")

    assert completed[0]["p99_latency_ms"] == pytest.approx(99.01)
    assert completed[0]["p99_source"] == "k6_raw_empirical_linear"
    assert failed == []
    assert errors == []
