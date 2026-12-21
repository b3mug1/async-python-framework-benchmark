"""Create publication-oriented figures from completed run-level data only."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from matplotlib.lines import Line2D

# Baseline stacks first, then the control stacks (one changed factor each).
FRAMEWORKS = ["fastapi", "aiohttp", "sanic", "fastapi_asyncio", "aiohttp_uvloop", "sanic_uvicorn"]
COLORS = {
    "fastapi": "#2364AA",
    "aiohttp": "#F28E2B",
    "sanic": "#2A9D66",
    "fastapi_asyncio": "#7FA7D6",
    "aiohttp_uvloop": "#B5651D",
    "sanic_uvicorn": "#8CCFA8",
}
WORKLOAD_COLORS = {
    "http": "#264653",
    "json": "#2A9D8F",
    "io_bound": "#E9C46A",
    "database": "#F4A261",
    "cpu_bound": "#E76F51",
}
WORKLOADS = ["http", "json", "io_bound", "database", "cpu_bound"]
MARKERS = {
    "fastapi": "o",
    "aiohttp": "s",
    "sanic": "^",
    "fastapi_asyncio": "P",
    "aiohttp_uvloop": "D",
    "sanic_uvicorn": "v",
}


def frameworks_in(frame: pd.DataFrame) -> list[str]:
    """Stacks present in the data, in the fixed plotting order."""
    present = set(frame["framework"].dropna().unique()) if "framework" in frame else set()
    return [framework for framework in FRAMEWORKS if framework in present]


def mean_ci(values: pd.Series) -> tuple[float, float, float]:
    clean = pd.to_numeric(values, errors="coerce").dropna().to_numpy(dtype=float)
    if clean.size == 0:
        return np.nan, np.nan, np.nan
    mean = float(np.mean(clean))
    if clean.size < 2:
        return mean, np.nan, np.nan
    margin = float(stats.t.ppf(0.975, clean.size - 1) * stats.sem(clean))
    return mean, mean - margin, mean + margin


def save_figure(figure: plt.Figure, output_root: Path, stem: str) -> None:
    output_root.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_root / f"{stem}.png", dpi=300, bbox_inches="tight")
    figure.savefig(output_root / f"{stem}.pdf", bbox_inches="tight")
    figure.savefig(output_root / f"{stem}.svg", bbox_inches="tight")
    plt.close(figure)


def empty_figure(output_root: Path, stem: str, title: str, ylabel: str) -> None:
    figure, axis = plt.subplots(figsize=(9, 5.5))
    axis.set_title(title)
    axis.set_xlabel("Concurrency (virtual users)")
    axis.set_ylabel(ylabel)
    axis.text(
        0.5,
        0.5,
        "No completed measurements are available.\nRun a pilot before interpreting results.",
        ha="center",
        va="center",
        transform=axis.transAxes,
    )
    axis.grid(True, alpha=0.25)
    save_figure(figure, output_root, stem)


def annotate_no_runs(axis: plt.Axes, y_position: float = 0.5) -> None:
    axis.text(
        0.5,
        y_position,
        "No completed runs",
        ha="center",
        va="center",
        transform=axis.transAxes,
        color="#555555",
    )


def workload_panel_figure(
    frame: pd.DataFrame,
    output_root: Path,
    *,
    metric: str,
    title: str,
    ylabel: str,
    stem: str,
) -> None:
    if frame.empty or metric not in frame:
        empty_figure(output_root, stem, title, ylabel)
        return
    figure, axes = plt.subplots(2, 3, figsize=(15, 8), sharex=False)
    axes_flat = axes.ravel()
    for index, workload in enumerate(WORKLOADS):
        axis = axes_flat[index]
        subset = frame[frame["workload"] == workload]
        plotted = False
        for framework in frameworks_in(frame):
            group = subset[subset["framework"] == framework]
            points = []
            for concurrency in sorted(group["concurrency_vus"].dropna().unique()):
                mean, lower, upper = mean_ci(group[group["concurrency_vus"] == concurrency][metric])
                if np.isnan(mean):
                    continue
                points.append((concurrency, mean, lower, upper))
            if not points:
                continue
            x, means, lower, upper = map(np.asarray, zip(*points, strict=True))
            yerr = np.vstack([means - lower, upper - means]) if np.isfinite(lower).all() else None
            axis.errorbar(
                x,
                means,
                yerr=yerr,
                color=COLORS[framework],
                marker=MARKERS[framework],
                linewidth=1.8,
                capsize=3,
                label=framework,
            )
            plotted = True
        axis.set_title(workload.replace("_", " ").title())
        axis.set_xlabel("Concurrency (virtual users)")
        axis.set_ylabel(ylabel)
        axis.grid(True, alpha=0.25)
        if not plotted:
            annotate_no_runs(axis)
    axes_flat[-1].axis("off")
    handles, labels = [], []
    for axis in axes_flat:
        axis_handles, axis_labels = axis.get_legend_handles_labels()
        for handle, label in zip(axis_handles, axis_labels, strict=True):
            if label not in labels:
                handles.append(handle)
                labels.append(label)
    if handles:
        figure.legend(
            handles,
            labels,
            loc="upper center",
            bbox_to_anchor=(0.5, 0.95),
            ncol=3,
            frameon=False,
        )
    figure.suptitle(title, y=0.985)
    figure.tight_layout(rect=(0, 0, 1, 0.88 if handles else 0.92))
    save_figure(figure, output_root, stem)


def resource_figure(
    frame: pd.DataFrame,
    output_root: Path,
    *,
    metric: str,
    title: str,
    ylabel: str,
    stem: str,
) -> None:
    if frame.empty or metric not in frame:
        empty_figure(output_root, stem, title, ylabel)
        return
    figure, axes = plt.subplots(2, 3, figsize=(15, 8))
    axes_flat = axes.ravel()
    for index, workload in enumerate(WORKLOADS):
        axis = axes_flat[index]
        subset = frame[frame["workload"] == workload]
        concurrency_levels = sorted(subset["concurrency_vus"].dropna().unique())
        if not concurrency_levels:
            axis.set_title(workload.replace("_", " ").title())
            axis.text(0.5, 0.5, "No completed runs", ha="center", va="center", transform=axis.transAxes)
            continue
        chosen_concurrency = max(concurrency_levels)
        subset = subset[subset["concurrency_vus"] == chosen_concurrency]
        centers = np.arange(len(frameworks_in(frame)), dtype=float)
        for pos, framework in enumerate(frameworks_in(frame)):
            group = subset[subset["framework"] == framework]
            mean, lower, upper = mean_ci(group[metric])
            if np.isnan(mean):
                continue
            axis.bar(pos, mean, color=COLORS[framework], width=0.62, label=framework)
            if np.isfinite(lower) and np.isfinite(upper):
                axis.errorbar(pos, mean, yerr=[[mean - lower], [upper - mean]], color="black", capsize=4)
        axis.set_xticks(centers, frameworks_in(frame), rotation=15)
        axis.set_title(f"{workload.replace('_', ' ').title()} ({chosen_concurrency} VUs)")
        axis.set_ylabel(ylabel)
        axis.grid(axis="y", alpha=0.25)
    axes_flat[-1].axis("off")
    figure.suptitle(title + " (application container)", y=0.985)
    figure.tight_layout(rect=(0, 0, 1, 0.92))
    save_figure(figure, output_root, stem)


def relative_throughput_figure(frame: pd.DataFrame, output_root: Path) -> None:
    stem = "framework_performance_by_workload"
    if frame.empty:
        empty_figure(output_root, stem, "Throughput relative to FastAPI", "Throughput (FastAPI = 100%)")
        return
    figure, axes = plt.subplots(2, 3, figsize=(15, 8))
    axes_flat = axes.ravel()
    for index, workload in enumerate(WORKLOADS):
        axis = axes_flat[index]
        subset = frame[frame["workload"] == workload]
        plotted = False
        for framework in frameworks_in(frame):
            group = subset[subset["framework"] == framework]
            points = []
            for concurrency in sorted(group["concurrency_vus"].dropna().unique()):
                cell = subset[subset["concurrency_vus"] == concurrency]
                baseline, _, _ = mean_ci(cell[cell["framework"] == "fastapi"]["requests_per_second"])
                value, _, _ = mean_ci(cell[cell["framework"] == framework]["requests_per_second"])
                if np.isnan(baseline) or baseline == 0 or np.isnan(value):
                    continue
                points.append((concurrency, 100 * value / baseline))
            if points:
                x, y = zip(*points, strict=True)
                axis.plot(x, y, color=COLORS[framework], marker=MARKERS[framework], label=framework)
                plotted = True
        axis.axhline(100, color="#555555", linestyle="--", linewidth=1)
        axis.set_title(workload.replace("_", " ").title())
        axis.set_xlabel("Concurrency (virtual users)")
        axis.set_ylabel("Requests/s (FastAPI = 100%)")
        axis.grid(True, alpha=0.25)
        if not plotted:
            annotate_no_runs(axis, y_position=0.72)
    axes_flat[-1].axis("off")
    handles, labels = [], []
    for axis in axes_flat:
        axis_handles, axis_labels = axis.get_legend_handles_labels()
        for handle, label in zip(axis_handles, axis_labels, strict=True):
            if label not in labels:
                handles.append(handle)
                labels.append(label)
    if handles:
        figure.legend(
            handles,
            labels,
            loc="upper center",
            bbox_to_anchor=(0.5, 0.95),
            ncol=3,
            frameon=False,
        )
    figure.suptitle("Framework throughput relative to the FastAPI baseline", y=0.985)
    figure.tight_layout(rect=(0, 0, 1, 0.88 if handles else 0.92))
    save_figure(figure, output_root, stem)


def tradeoff_figure(frame: pd.DataFrame, output_root: Path) -> None:
    stem = "throughput_latency_tradeoff"
    if frame.empty:
        empty_figure(output_root, stem, "Throughput versus p95 latency", "Requests per second")
        return
    figure, axis = plt.subplots(figsize=(10, 7))
    for workload in WORKLOADS:
        subset = frame[frame["workload"] == workload]
        for framework in frameworks_in(frame):
            group = subset[subset["framework"] == framework]
            axis.scatter(
                group["p95_latency_ms"],
                group["requests_per_second"],
                color=WORKLOAD_COLORS[workload],
                marker=MARKERS[framework],
                alpha=0.45,
                s=30,
            )
    workload_handles = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=WORKLOAD_COLORS[w], label=w, markersize=8)
        for w in WORKLOADS
    ]
    framework_handles = [
        Line2D([0], [0], marker=MARKERS[f], color="#444444", linestyle="None", label=f, markersize=7)
        for f in frameworks_in(frame)
    ]
    first_legend = axis.legend(handles=workload_handles, title="Workload", loc="best")
    axis.add_artist(first_legend)
    axis.legend(handles=framework_handles, title="Framework", loc="lower right")
    axis.set_xscale("log")
    axis.set_title("Run-level throughput and tail-latency trade-off")
    axis.set_xlabel("Client-observed p95 request duration (ms, log scale)")
    axis.set_ylabel("Throughput (requests/s)")
    axis.grid(True, alpha=0.25)
    save_figure(figure, output_root, stem)


def generate_figures(metrics_csv: Path, output_root: Path) -> int:
    if not metrics_csv.exists():
        frame = pd.DataFrame()
    else:
        frame = pd.read_csv(metrics_csv)
    workload_panel_figure(
        frame,
        output_root,
        metric="requests_per_second",
        title="Throughput versus concurrency",
        ylabel="Throughput (requests/s)",
        stem="throughput_vs_concurrency",
    )
    workload_panel_figure(
        frame,
        output_root,
        metric="p95_latency_ms",
        title="P95 request duration versus concurrency",
        ylabel="P95 duration (ms)",
        stem="p95_latency_vs_concurrency",
    )
    workload_panel_figure(
        frame,
        output_root,
        metric="p99_latency_ms",
        title="P99 request duration versus concurrency",
        ylabel="P99 duration (ms)",
        stem="p99_latency_vs_concurrency",
    )
    resource_figure(
        frame,
        output_root,
        metric="mean_cpu_percent",
        title="CPU utilization comparison",
        ylabel="Mean Docker CPU (%)",
        stem="cpu_utilization_comparison",
    )
    resource_figure(
        frame,
        output_root,
        metric="mean_memory_mib",
        title="Memory consumption comparison",
        ylabel="Mean memory (MiB)",
        stem="memory_consumption_comparison",
    )
    relative_throughput_figure(frame, output_root)
    tradeoff_figure(frame, output_root)
    return len(frame)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics", type=Path, default=Path("results/processed/run_metrics.csv"))
    parser.add_argument("--output", type=Path, default=Path("results/figures"))
    arguments = parser.parse_args(argv)
    count = generate_figures(arguments.metrics, arguments.output)
    print(f"Generated seven figures from {count} completed experiment runs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
