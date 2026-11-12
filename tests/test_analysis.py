from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from analysis.analyze import analyze
from analysis.plots import generate_figures
from analysis.statistics import compare_frameworks, holm_adjust, summarize_runs
from tests.test_experiment_runner import summary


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
