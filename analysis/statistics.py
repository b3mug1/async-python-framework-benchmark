"""Run-level summaries and exploratory pairwise inference."""

from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

METRICS = [
    "requests_per_second",
    "p95_latency_ms",
    "p99_latency_ms",
    "http_failed_rate",
    "mean_cpu_percent",
    "mean_memory_mib",
    "mean_database_cpu_percent",
    "mean_database_memory_mib",
]
GROUP_COLUMNS = ["workload", "concurrency_vus", "framework"]


def confidence_interval(values: np.ndarray, confidence: float = 0.95) -> tuple[float | None, float | None]:
    if values.size < 2:
        return None, None
    standard_error = stats.sem(values, nan_policy="omit")
    critical_value = stats.t.ppf((1 + confidence) / 2, df=values.size - 1)
    mean = float(np.mean(values))
    margin = float(critical_value * standard_error)
    return mean - margin, mean + margin


def summarize_runs(frame: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    if frame.empty:
        return pd.DataFrame(columns=GROUP_COLUMNS + ["metric", "n", "mean", "median", "std", "ci95_low", "ci95_high"])
    for group_key, group in frame.groupby(GROUP_COLUMNS, dropna=False, sort=True):
        group_values = dict(zip(GROUP_COLUMNS, group_key, strict=True))
        for metric in METRICS:
            if metric not in group:
                continue
            series = pd.to_numeric(group[metric], errors="coerce").dropna()
            values = series.to_numpy(dtype=float)
            lower, upper = confidence_interval(values)
            rows.append(
                {
                    **group_values,
                    "metric": metric,
                    "n": int(values.size),
                    "mean": float(np.mean(values)) if values.size else np.nan,
                    "median": float(np.median(values)) if values.size else np.nan,
                    "std": float(np.std(values, ddof=1)) if values.size > 1 else np.nan,
                    "ci95_low": lower,
                    "ci95_high": upper,
                }
            )
    return pd.DataFrame(rows)


def _welch_comparison(first: np.ndarray, second: np.ndarray) -> dict[str, Any]:
    n_first, n_second = first.size, second.size
    mean_first, mean_second = float(np.mean(first)), float(np.mean(second))
    variance_first = float(np.var(first, ddof=1))
    variance_second = float(np.var(second, ddof=1))
    difference = mean_first - mean_second
    first_term = variance_first / n_first
    second_term = variance_second / n_second
    standard_error = float(np.sqrt(first_term + second_term))
    denominator = (first_term**2 / (n_first - 1)) + (second_term**2 / (n_second - 1))
    degrees_freedom = (first_term + second_term) ** 2 / denominator if denominator > 0 else float(n_first + n_second - 2)
    if standard_error > 0:
        critical = float(stats.t.ppf(0.975, degrees_freedom))
        lower = difference - critical * standard_error
        upper = difference + critical * standard_error
    else:
        lower = upper = difference

    shapiro_first = float(stats.shapiro(first).pvalue) if n_first >= 3 else np.nan
    shapiro_second = float(stats.shapiro(second).pvalue) if n_second >= 3 else np.nan
    use_welch = (
        n_first >= 5
        and n_second >= 5
        and shapiro_first >= 0.05
        and shapiro_second >= 0.05
        and standard_error > 0
    )
    if use_welch:
        test_method = "Welch two-sample t-test"
        test_result = stats.ttest_ind(first, second, equal_var=False, nan_policy="omit")
        p_value = float(test_result.pvalue)
        test_statistic = float(test_result.statistic)
        rank_biserial = np.nan
    else:
        test_method = "Mann-Whitney U test"
        test_result = stats.mannwhitneyu(first, second, alternative="two-sided", method="auto")
        p_value = float(test_result.pvalue)
        test_statistic = float(test_result.statistic)
        rank_biserial = 2 * test_statistic / (n_first * n_second) - 1

    pooled_degrees = n_first + n_second - 2
    pooled_variance = (
        ((n_first - 1) * variance_first + (n_second - 1) * variance_second) / pooled_degrees
        if pooled_degrees > 0
        else 0.0
    )
    pooled_std = float(np.sqrt(pooled_variance))
    correction = 1 - 3 / (4 * pooled_degrees - 1) if pooled_degrees > 0 else np.nan
    hedges_g = correction * difference / pooled_std if pooled_std > 0 else (0.0 if difference == 0 else np.nan)
    relative_percent = 100 * difference / abs(mean_second) if mean_second != 0 else np.nan
    return {
        "n_first": int(n_first),
        "n_second": int(n_second),
        "mean_difference": difference,
        "relative_difference_percent": relative_percent,
        "difference_ci95_low": lower,
        "difference_ci95_high": upper,
        "mean_difference_ci_method": "Welch-Satterthwaite t interval",
        "test_method": test_method,
        "test_statistic": test_statistic,
        "shapiro_p_first": shapiro_first,
        "shapiro_p_second": shapiro_second,
        "degrees_freedom": degrees_freedom,
        "p_value": p_value,
        "hedges_g": hedges_g,
        "rank_biserial_correlation": rank_biserial,
    }


def holm_adjust(p_values: list[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values, retaining the original order."""
    count = len(p_values)
    order = np.argsort(p_values)
    adjusted = np.empty(count, dtype=float)
    running_max = 0.0
    for rank, index in enumerate(order):
        candidate = min(1.0, (count - rank) * p_values[int(index)])
        running_max = max(running_max, candidate)
        adjusted[int(index)] = running_max
    return adjusted.tolist()


def compare_frameworks(frame: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    if frame.empty:
        return pd.DataFrame(
            columns=["workload", "concurrency_vus", "metric", "framework_first", "framework_second", "n_first", "n_second", "p_value", "p_holm"]
        )
    for (workload, concurrency), cell in frame.groupby(["workload", "concurrency_vus"], dropna=False, sort=True):
        for metric in METRICS:
            if metric not in cell:
                continue
            samples = {
                framework: pd.to_numeric(group[metric], errors="coerce").dropna().to_numpy(dtype=float)
                for framework, group in cell.groupby("framework", sort=True)
            }
            metric_rows: list[dict[str, Any]] = []
            for first_name, second_name in combinations(sorted(samples), 2):
                first, second = samples[first_name], samples[second_name]
                row: dict[str, Any] = {
                    "workload": workload,
                    "concurrency_vus": concurrency,
                    "metric": metric,
                    "framework_first": first_name,
                    "framework_second": second_name,
                    "inference_label": "exploratory independent-run comparison; Welch when normality is not rejected, otherwise Mann-Whitney",
                }
                if first.size >= 2 and second.size >= 2:
                    row.update(_welch_comparison(first, second))
                else:
                    row.update(
                        {
                            "n_first": int(first.size),
                            "n_second": int(second.size),
                            "mean_difference": np.nan,
                            "relative_difference_percent": np.nan,
                            "difference_ci95_low": np.nan,
                            "difference_ci95_high": np.nan,
                            "mean_difference_ci_method": "Welch-Satterthwaite t interval",
                            "test_method": "not computed: fewer than two repetitions per framework",
                            "test_statistic": np.nan,
                            "shapiro_p_first": np.nan,
                            "shapiro_p_second": np.nan,
                            "degrees_freedom": np.nan,
                            "p_value": np.nan,
                            "hedges_g": np.nan,
                            "rank_biserial_correlation": np.nan,
                        }
                    )
                metric_rows.append(row)
            valid_indices = [index for index, row in enumerate(metric_rows) if pd.notna(row.get("p_value"))]
            adjusted = holm_adjust([float(metric_rows[index]["p_value"]) for index in valid_indices])
            for index, row in enumerate(metric_rows):
                row["p_holm"] = adjusted[valid_indices.index(index)] if index in valid_indices else np.nan
                rows.append(row)
    return pd.DataFrame(rows)
