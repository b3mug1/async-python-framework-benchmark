"""Quick progress monitor for the benchmark campaign."""
from __future__ import annotations

from pathlib import Path

from experiments.runner import build_tasks, load_config, load_previous_results, task_signature

project_root = Path(__file__).resolve().parents[1]
config = load_config(project_root / "experiments" / "experiment_config.yaml")
results_raw = project_root / config.results_root / "raw"
results_failed = project_root / config.results_root / "failed"

tasks = build_tasks(config, pilot=False, selected_frameworks=None)
completed_keys, attempts = load_previous_results(results_raw, results_failed)

completed_by_cell: dict[tuple[str, str, int], list[int]] = {}
for task in tasks:
    key = task_signature(task, config)
    if key in completed_keys:
        cell = (task["framework"], task["workload"], task["concurrency_vus"])
        completed_by_cell.setdefault(cell, []).append(task["repetition"])

raw_dirs = [d for d in results_raw.iterdir() if d.is_dir() and d.name != ".gitkeep"] if results_raw.exists() else []
failed_dirs = [d for d in results_failed.iterdir() if d.is_dir() and d.name != ".gitkeep"] if results_failed.exists() else []

total = len(tasks)
done_unique = len(completed_keys)
remaining = total - done_unique
pct = done_unique / total * 100 if total else 0.0

print(f"\n{'=' * 64}")
print(f"  BENCHMARK PROGRESS (by task signature): {done_unique}/{total} ({pct:.1f}%)")
print(f"{'=' * 64}")
print(f"  Unique tasks completed: {done_unique}")
print(f"  Raw result folders:     {len(raw_dirs)}")
print(f"  Remaining tasks:        {remaining}")
print(f"  Failed/interrupted:     {len(failed_dirs)}")
eta_hours = remaining * 85 / 3600
print(f"  Estimated time left:    ~{eta_hours:.1f} hours at ~85s/run")
print()

print("  Coverage matrix (unique reps done / 25 per framework×workload):")
print(f"  {'':12s}", end="")
for w in config.workloads:
    print(f"  {w[:8]:8s}", end="")
print()
for f in config.frameworks:
    print(f"  {f:12s}", end="")
    for w in config.workloads:
        done_fw_w = sum(len(completed_by_cell.get((f, w, v), [])) for v in config.concurrency)
        print(f"  {done_fw_w:2d}/{len(config.concurrency) * config.repetitions:<5d}", end="")
    print()

print("\n  Completed cells:")
for (fw, wl, vu), reps_done in sorted(completed_by_cell.items()):
    print(f"    {fw:8s} {wl:10s} VU={vu:3d}: {len(reps_done)}/{config.repetitions} reps {sorted(reps_done)}")
print(f"{'=' * 64}\n")
