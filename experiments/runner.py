"""Randomized, single-application-at-a-time k6 experiment runner."""

from __future__ import annotations

import argparse
from functools import lru_cache
import csv
import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import uuid
from urllib.parse import urlsplit
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from apps.shared.workloads import cpu_workload
from experiments.metadata import (
    application_metadata_command,
    collect_host_metadata,
    collect_host_dependency_versions,
    git_commit,
    git_worktree_clean,
    parse_application_metadata,
    utc_now,
)
from experiments.monitor import ResourceMonitor

# A "framework" value is a deployment stack: a Docker Compose service whose
# framework, HTTP server and event loop are fixed. The first three are the
# documented default stacks; the control stacks each change one factor.
Framework = Literal["fastapi", "aiohttp", "sanic", "fastapi_asyncio", "aiohttp_uvloop", "sanic_uvicorn"]
Workload = Literal["http", "json", "io_bound", "database", "cpu_bound"]
SCRIPT_BY_WORKLOAD = {
    "http": "http.js",
    "json": "json.js",
    "io_bound": "io_bound.js",
    "database": "database.js",
    "cpu_bound": "cpu_bound.js",
}
STACKS: dict[str, dict[str, str]] = {
    "fastapi": {"base_framework": "fastapi", "server": "uvicorn", "event_loop": "uvloop", "role": "baseline"},
    "aiohttp": {"base_framework": "aiohttp", "server": "aiohttp.web.run_app", "event_loop": "asyncio", "role": "baseline"},
    "sanic": {"base_framework": "sanic", "server": "Sanic native server", "event_loop": "uvloop", "role": "baseline"},
    "fastapi_asyncio": {"base_framework": "fastapi", "server": "uvicorn", "event_loop": "asyncio", "role": "control"},
    "aiohttp_uvloop": {"base_framework": "aiohttp", "server": "aiohttp.web.run_app", "event_loop": "uvloop", "role": "control"},
    "sanic_uvicorn": {"base_framework": "sanic", "server": "uvicorn", "event_loop": "uvloop", "role": "control"},
}
SERVER_CONFIG = {
    stack: {
        "server": spec["server"],
        "event_loop": spec["event_loop"],
        "base_framework": spec["base_framework"],
        "stack_role": spec["role"],
        "workers": 1,
        "reload": False,
        "access_log": False,
    }
    for stack, spec in STACKS.items()
}


class RunnerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    random_seed: int
    base_url: str = Field(min_length=1)
    app_port: int = Field(ge=1, le=65535)
    warmup_duration: str
    measurement_duration: str
    repetitions: int = Field(ge=1, le=100)
    concurrency: list[int] = Field(min_length=1)
    frameworks: list[Framework] = Field(min_length=1)
    workloads: list[Workload] = Field(min_length=1)
    health_timeout_seconds: int = Field(ge=5, le=600)
    process_timeout_seconds: int = Field(ge=30, le=86400)
    resource_interval_seconds: float = Field(gt=0, le=60)
    lock_timeout_seconds: int = Field(ge=0, le=3600)
    load_generator_saturation_threshold_percent: float = Field(gt=0, le=100)
    host_saturation_threshold_percent: float = Field(gt=0, le=100)
    results_root: str
    container_cpu_limit: float = Field(gt=0)
    container_memory_limit_bytes: int = Field(gt=0)
    db_pool_min_size: int = Field(ge=1, le=100)
    db_pool_max_size: int = Field(ge=1, le=100)
    io_delay_ms: int = Field(ge=0, le=5000)
    cpu_iterations: int = Field(ge=1, le=2_000_000)

    @field_validator("warmup_duration", "measurement_duration")
    @classmethod
    def valid_duration(cls, value: str) -> str:
        if not isinstance(value, str) or not value.endswith(("ms", "s", "m")):
            raise ValueError("duration must use ms, s, or m, for example '15s'")
        number = value[:-2] if value.endswith("ms") else value[:-1]
        try:
            amount = float(number)
        except ValueError as exc:
            raise ValueError("duration must start with a positive number") from exc
        if not math.isfinite(amount) or amount <= 0:
            raise ValueError("duration must be positive")
        return value

    @field_validator("base_url")
    @classmethod
    def valid_base_url(cls, value: str) -> str:
        normalized = value.rstrip("/")
        parsed = urlsplit(normalized)
        if parsed.scheme != "http" or not parsed.hostname or parsed.path or parsed.query or parsed.fragment:
            raise ValueError("base_url must be an http origin without a path, query, or fragment")
        return normalized

    @model_validator(mode="after")
    def valid_dimensions(self) -> "RunnerConfig":
        if self.db_pool_min_size > self.db_pool_max_size:
            raise ValueError("db_pool_min_size cannot exceed db_pool_max_size")
        parsed_url = urlsplit(self.base_url)
        if parsed_url.port != self.app_port:
            raise ValueError("base_url port must match app_port")
        if duration_seconds(self.warmup_duration) + duration_seconds(self.measurement_duration) + 30 > self.process_timeout_seconds:
            raise ValueError("process_timeout_seconds must exceed warm-up + measurement duration by at least 30 seconds")
        for name, values in (
            ("concurrency", self.concurrency),
            ("frameworks", self.frameworks),
            ("workloads", self.workloads),
        ):
            if len(values) != len(set(values)):
                raise ValueError(f"{name} entries must be unique")
        if any(value < 1 or value > 1000 for value in self.concurrency):
            raise ValueError("concurrency levels must be between 1 and 1000")
        return self


def duration_seconds(value: str) -> float:
    if value.endswith("ms"):
        return float(value[:-2]) / 1000
    if value.endswith("m"):
        return float(value[:-1]) * 60
    return float(value[:-1])


def load_config(path: Path) -> RunnerConfig:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"Cannot read configuration file {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("Experiment configuration must be a YAML mapping")
    return RunnerConfig.model_validate(raw)


@contextmanager
def exclusive_lock(path: Path, timeout_seconds: int) -> Iterator[None]:
    """Hold a cross-platform process lock so benchmark runs cannot overlap."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+b")
    acquired = False
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            if handle.read(1) == b"":
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            deadline = time.monotonic() + timeout_seconds
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    acquired = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("another experiment runner holds the lock")
                    time.sleep(0.2)
        else:
            import fcntl

            deadline = time.monotonic() + timeout_seconds
            while True:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    acquired = True
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("another experiment runner holds the lock")
                    time.sleep(0.2)
        yield
    finally:
        try:
            if acquired and os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            elif acquired:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


def write_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    temporary.replace(path)


def run_command(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout_seconds: float,
    log: Any | None = None,
    check: bool = True,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        input=input_text,
        stdout=log if log is not None else subprocess.PIPE,
        stderr=subprocess.STDOUT if log is not None else subprocess.PIPE,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )
    if check and result.returncode != 0:
        output = result.stdout if log is None else "see execution.log"
        raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(command)}; {output}")
    return result


def ensure_dependencies() -> dict[str, str]:
    project_root = Path(__file__).resolve().parents[1]
    missing_lock_artifacts = [
        name
        for name in ("uv.lock", "requirements-runtime.lock.txt")
        if not (project_root / name).is_file()
    ]
    if missing_lock_artifacts:
        raise RuntimeError(
            "Generate the reproducibility artifacts before benchmarking: "
            + ", ".join(missing_lock_artifacts)
            + "; run scripts/lock_dependencies.py"
        )
    missing = [name for name in ("docker", "k6") if shutil.which(name) is None]
    if missing:
        raise RuntimeError("Required host commands are missing: " + ", ".join(missing))
    try:
        import psutil  # noqa: F401
        import yaml  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("Install locked project dependencies with: uv sync --locked") from exc
    docker = run_command(["docker", "--version"], cwd=Path.cwd(), env=os.environ.copy(), timeout_seconds=10)
    compose = run_command(["docker", "compose", "version"], cwd=Path.cwd(), env=os.environ.copy(), timeout_seconds=10)
    k6 = run_command(["k6", "version"], cwd=Path.cwd(), env=os.environ.copy(), timeout_seconds=10)
    return {
        "docker": (docker.stdout or "").strip(),
        "docker_compose": (compose.stdout or "").strip(),
        "k6": (k6.stdout or "").strip(),
    }


def compose_command(profile: str | None, *arguments: str) -> list[str]:
    command = ["docker", "compose"]
    if profile:
        command.extend(["--profile", profile])
    command.extend(arguments)
    return command


def wait_for_database(project_root: Path, env: dict[str, str], timeout_seconds: int) -> None:
    deadline = time.monotonic() + timeout_seconds
    probe = compose_command(
        None,
        "exec",
        "-T",
        "db",
        "sh",
        "-c",
        'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
    )
    while time.monotonic() < deadline:
        result = run_command(probe, cwd=project_root, env=env, timeout_seconds=5, check=False)
        if result.returncode == 0:
            return
        time.sleep(1)
    raise TimeoutError("PostgreSQL did not become ready before the configured timeout")


def prepare_database(project_root: Path, env: dict[str, str], timeout_seconds: int) -> None:
    run_command(compose_command(None, "up", "-d", "db"), cwd=project_root, env=env, timeout_seconds=timeout_seconds)
    wait_for_database(project_root, env, timeout_seconds)
    init_sql = (project_root / "database" / "init.sql").read_text(encoding="utf-8")
    reset_sql = "DROP TABLE IF EXISTS benchmark_items;\n" + init_sql
    command = compose_command(
        None,
        "exec",
        "-T",
        "db",
        "sh",
        "-c",
        'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
    )
    run_command(command, cwd=project_root, env=env, timeout_seconds=timeout_seconds, input_text=reset_sql)


def wait_for_health(base_url: str, timeout_seconds: int) -> None:
    deadline = time.monotonic() + timeout_seconds
    last_error = "no health response"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=2) as response:
                payload = json.loads(response.read())
                if response.status == 200 and payload == {"status": "ok"}:
                    return
                last_error = f"unexpected health response: status={response.status}, payload={payload!r}"
        except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        time.sleep(1)
    raise TimeoutError(f"Application health check timed out: {last_error}")


def read_runtime(base_url: str) -> dict[str, Any]:
    """Return the event loop the application reports for a live request."""
    try:
        with urllib.request.urlopen(f"{base_url}/runtime", timeout=5) as response:
            payload = json.loads(response.read())
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read application runtime: {type(exc).__name__}: {exc}") from exc
    if not isinstance(payload, dict) or "event_loop" not in payload:
        raise RuntimeError(f"Unexpected runtime response: {payload!r}")
    return payload


def verify_runtime(stack: str, runtime: dict[str, Any]) -> None:
    expected = STACKS[stack]["event_loop"]
    if runtime.get("event_loop") != expected:
        raise RuntimeError(
            f"Stack {stack} must run on {expected}, but the application reports {runtime.get('event_loop')!r}"
        )


def task_signature(task: dict[str, Any], config: RunnerConfig) -> str:
    source = {
        **task,
        "random_seed": config.random_seed,
        "warmup_duration": config.warmup_duration,
        "measurement_duration": config.measurement_duration,
        "io_delay_ms": config.io_delay_ms,
        "cpu_iterations": config.cpu_iterations,
        "db_pool_min_size": config.db_pool_min_size,
        "db_pool_max_size": config.db_pool_max_size,
        "container_cpu_limit": config.container_cpu_limit,
        "container_memory_limit_bytes": config.container_memory_limit_bytes,
    }
    encoded = json.dumps(source, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_previous_results(raw_root: Path, failed_root: Path) -> tuple[set[str], dict[str, int]]:
    completed: set[str] = set()
    attempts: dict[str, int] = {}
    for root in (raw_root, failed_root):
        if not root.exists():
            continue
        for metadata_path in root.glob("experiment_*/metadata.json"):
            try:
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            task_key = metadata.get("task_key")
            if task_key:
                attempts[task_key] = attempts.get(task_key, 0) + 1
                if metadata.get("status") == "completed":
                    completed.add(task_key)
    return completed, attempts


def recover_interrupted(raw_root: Path, failed_root: Path) -> None:
    if not raw_root.exists():
        return
    failed_root.mkdir(parents=True, exist_ok=True)
    for metadata_path in raw_root.glob("experiment_*/metadata.json"):
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if metadata.get("status") != "running":
            continue
        metadata["status"] = "interrupted"
        metadata["finished_at_utc"] = utc_now()
        metadata["failure_reason"] = "runner stopped before the experiment completed"
        write_json(metadata_path, metadata)
        destination = failed_root / metadata_path.parent.name
        if not destination.exists():
            shutil.move(str(metadata_path.parent), str(destination))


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
            if isinstance(value, (int, float)) and math.isfinite(value):
                samples.append(float(value))
    if not samples:
        return None
    samples.sort()
    position = (percentile / 100) * (len(samples) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    return samples[lower] + (samples[upper] - samples[lower]) * (position - lower)


def metrics_from_summary(path: Path, raw_path: Path | None = None) -> dict[str, Any]:
    summary = json.loads(path.read_text(encoding="utf-8"))
    metrics = summary.get("metrics", {})

    def values(name: str) -> dict[str, Any]:
        metric = metrics.get(name)
        if not isinstance(metric, dict):
            raise ValueError(f"k6 summary is missing metric {name!r}")
        nested_values = metric.get("values")
        if isinstance(nested_values, dict):
            return nested_values
        return metric

    request_values = values("http_reqs")
    duration_values = values("http_req_duration")
    check_values = values("checks")
    failed_values = values("http_req_failed")
    total = int(request_values.get("count", 0))
    successful_checks = int(check_values.get("passes", 0))
    failed_checks = int(check_values.get("fails", 0))
    failed_http = float(failed_values.get("rate", failed_values.get("value", 0.0)))
    p99_latency = duration_values.get("p(99)")
    p99_source = "k6_summary"
    if p99_latency is None and raw_path is not None:
        p99_latency = percentile_from_k6_raw(raw_path, "http_req_duration", 99)
        p99_source = "k6_raw_empirical_linear"
    return {
        "total_requests": total,
        "successful_requests": successful_checks,
        "failed_requests": max(total - successful_checks, failed_checks),
        "http_failed_rate": failed_http,
        "requests_per_second": float(request_values.get("rate", 0.0)),
        "mean_latency_ms": float(duration_values.get("avg", 0.0)),
        "median_latency_ms": float(duration_values.get("med", 0.0)),
        "p95_latency_ms": float(duration_values.get("p(95)", 0.0)),
        "p99_latency_ms": float(p99_latency) if p99_latency is not None else None,
        "p99_source": p99_source if p99_latency is not None else None,
        "check_failures": failed_checks,
    }


def monitor_summary(path: Path) -> dict[str, float | int | None]:
    if not path.exists():
        return {"sample_count": 0}
    with path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if not rows:
        return {"sample_count": 0}

    def average(field: str) -> float | None:
        values = [float(row[field]) for row in rows if row.get(field, "") != ""]
        return sum(values) / len(values) if values else None

    def maximum(field: str) -> float | None:
        values = [float(row[field]) for row in rows if row.get(field, "") != ""]
        return max(values) if values else None

    return {
        "sample_count": len(rows),
        "mean_cpu_percent": average("app_docker_cpu_percent"),
        "mean_memory_bytes": average("app_memory_bytes"),
        "max_memory_bytes": maximum("app_memory_bytes"),
        "mean_database_cpu_percent": average("database_docker_cpu_percent"),
        "mean_database_memory_bytes": average("database_memory_bytes"),
        "mean_host_cpu_percent": average("host_cpu_percent"),
        "max_host_cpu_percent": maximum("host_cpu_percent"),
        "mean_load_generator_cpu_percent": average("load_generator_cpu_percent"),
        "max_load_generator_cpu_percent": maximum("load_generator_cpu_percent"),
    }


def run_monitored_k6(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout_seconds: float,
    log: Any,
    monitor: ResourceMonitor,
) -> None:
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    monitor.set_load_generator_pid(process.pid)
    try:
        return_code = process.wait(timeout=timeout_seconds)
    except KeyboardInterrupt:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        raise
    except subprocess.TimeoutExpired as exc:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        raise TimeoutError(f"k6 exceeded its {timeout_seconds:g}s timeout") from exc
    if return_code != 0:
        raise RuntimeError(f"k6 exited with status {return_code}; see execution.log")


def build_k6_command(
    *,
    script: Path,
    base_url: str,
    duration: str,
    vus: int,
    config: RunnerConfig,
    summary_path: Path,
    raw_path: Path | None = None,
) -> list[str]:
    command = ["k6", "run", "--summary-export", str(summary_path)]
    if raw_path is not None:
        command.extend(["--out", f"json={raw_path}"])
    for name, value in (
        ("BASE_URL", base_url),
        ("VUS", str(vus)),
        ("DURATION", duration),
        ("IO_DELAY_MS", str(config.io_delay_ms)),
        ("CPU_ITERATIONS", str(config.cpu_iterations)),
    ):
        command.extend(["-e", f"{name}={value}"])
    if script.name == "cpu_bound.js":
        command.extend(["-e", f"CPU_DIGEST={expected_cpu_digest(config.cpu_iterations)}"])
    command.append(str(script))
    return command


@lru_cache(maxsize=8)
def expected_cpu_digest(iterations: int) -> str:
    return str(cpu_workload(iterations)["digest"])


def framework_container_id(project_root: Path, framework: str, env: dict[str, str]) -> str:
    result = run_command(
        compose_command(framework, "ps", "-q", framework),
        cwd=project_root,
        env=env,
        timeout_seconds=10,
    )
    container_id = (result.stdout or "").strip()
    if not container_id:
        raise RuntimeError(f"Docker Compose did not return a container ID for {framework}")
    return container_id


def database_container_id(project_root: Path, env: dict[str, str]) -> str:
    result = run_command(
        compose_command(None, "ps", "-q", "db"),
        cwd=project_root,
        env=env,
        timeout_seconds=10,
    )
    container_id = (result.stdout or "").strip()
    if not container_id:
        raise RuntimeError("Docker Compose did not return a database container ID")
    return container_id


def run_one_task(
    *,
    project_root: Path,
    config: RunnerConfig,
    task: dict[str, Any],
    task_key: str,
    attempt: int,
    order_index: int,
    tool_versions: dict[str, str],
    host_metadata: dict[str, Any],
    raw_root: Path,
    failed_root: Path,
) -> str:
    experiment_id = f"experiment_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{uuid.uuid4().hex[:8]}"
    experiment_dir = raw_root / experiment_id
    experiment_dir.mkdir(parents=True, exist_ok=False)
    log_path = experiment_dir / "execution.log"
    metadata: dict[str, Any] = {
        "experiment_id": experiment_id,
        "task_key": task_key,
        "task": task,
        "attempt": attempt,
        "execution_order_index": order_index,
        "timestamp_utc": utc_now(),
        "framework": task["framework"],
        "workload": task["workload"],
        "concurrency_vus": task["concurrency_vus"],
        "repetition": task["repetition"],
        "warmup_duration": config.warmup_duration,
        "measurement_duration": config.measurement_duration,
        "random_seed": config.random_seed,
        "status": "running",
        "git_commit": git_commit(project_root),
        "git_worktree_clean": git_worktree_clean(project_root),
        "host": host_metadata,
        "host_dependency_versions": collect_host_dependency_versions(),
        "load_generator": tool_versions,
        "container_configuration": {
            "cpu_limit_cores": config.container_cpu_limit,
            "memory_limit_bytes": config.container_memory_limit_bytes,
            "worker_count": 1,
            "db_pool_min_size": config.db_pool_min_size,
            "db_pool_max_size": config.db_pool_max_size,
            "database_cpu_limit_cores": 2.0,
            "database_memory_limit_bytes": 1_073_741_824,
            "app_image": "python:3.12.16-slim-bookworm",
            "database_image": "postgres:17.11-alpine3.23",
            "resource_sampling_interval_seconds": config.resource_interval_seconds,
            "load_generator_saturation_threshold_percent": config.load_generator_saturation_threshold_percent,
            "host_saturation_threshold_percent": config.host_saturation_threshold_percent,
        },
        "server_configuration": SERVER_CONFIG[task["framework"]],
    }
    write_json(experiment_dir / "metadata.json", metadata)
    log_handle = log_path.open("a", encoding="utf-8", buffering=1)
    monitor: ResourceMonitor | None = None
    outcome = "failed"
    try:
        with log_handle:
            log_handle.write(f"Experiment {experiment_id} started at {utc_now()}\n")
            service = task["framework"]
            run_command(
                compose_command(service, "up", "-d", "--build", service),
                cwd=project_root,
                env=environment_for_run(config),
                timeout_seconds=config.process_timeout_seconds,
                log=log_handle,
            )
            wait_for_health(config.base_url, config.health_timeout_seconds)
            app_info = run_command(
                application_metadata_command(service),
                cwd=project_root,
                env=environment_for_run(config),
                timeout_seconds=30,
            )
            metadata["application"] = parse_application_metadata(app_info.stdout or "")
            metadata["python_version"] = metadata["application"]["python_version"]
            metadata["dependency_versions"] = metadata["application"]["dependency_versions"]
            metadata["framework_version"] = metadata["dependency_versions"][STACKS[service]["base_framework"]]
            metadata["runtime"] = read_runtime(config.base_url)
            write_json(experiment_dir / "metadata.json", metadata)
            verify_runtime(service, metadata["runtime"])

            script = project_root / "benchmarks" / SCRIPT_BY_WORKLOAD[task["workload"]]
            warmup_summary = experiment_dir / "warmup_summary.json"
            warmup_command = build_k6_command(
                script=script,
                base_url=config.base_url,
                duration=config.warmup_duration,
                vus=task["concurrency_vus"],
                config=config,
                summary_path=warmup_summary,
            )
            run_command(
                warmup_command,
                cwd=project_root,
                env=environment_for_run(config),
                timeout_seconds=config.process_timeout_seconds,
                log=log_handle,
            )
            warmup_metrics = metrics_from_summary(warmup_summary)
            if warmup_metrics["total_requests"] <= 0 or warmup_metrics["failed_requests"] > 0:
                raise RuntimeError(f"Warm-up failed validation: {warmup_metrics}")

            container_id = framework_container_id(project_root, service, environment_for_run(config))
            db_id = database_container_id(project_root, environment_for_run(config))
            monitor = ResourceMonitor(
                container_id,
                db_id,
                experiment_dir / "resource_metrics.csv",
                config.resource_interval_seconds,
            )
            monitor.start()
            measurement_summary = experiment_dir / "k6_summary.json"
            raw_path = experiment_dir / "k6_raw.json"
            measurement_command = build_k6_command(
                script=script,
                base_url=config.base_url,
                duration=config.measurement_duration,
                vus=task["concurrency_vus"],
                config=config,
                summary_path=measurement_summary,
                raw_path=raw_path,
            )
            run_monitored_k6(
                measurement_command,
                cwd=project_root,
                env=environment_for_run(config),
                timeout_seconds=config.process_timeout_seconds,
                log=log_handle,
                monitor=monitor,
            )
            monitor_errors = monitor.stop()
            monitor = None
            if monitor_errors:
                raise RuntimeError("Resource collection failed: " + "; ".join(monitor_errors))

            metrics = metrics_from_summary(measurement_summary, raw_path)
            metadata["metrics"] = metrics
            metadata["resource_summary"] = monitor_summary(experiment_dir / "resource_metrics.csv")
            resource = metadata["resource_summary"]
            saturation_flags = []
            if (
                resource.get("max_load_generator_cpu_percent") is not None
                and resource["max_load_generator_cpu_percent"] >= config.load_generator_saturation_threshold_percent
            ):
                saturation_flags.append("load_generator_cpu_near_host_capacity")
            if (
                resource.get("max_host_cpu_percent") is not None
                and resource["max_host_cpu_percent"] >= config.host_saturation_threshold_percent
            ):
                saturation_flags.append("host_cpu_near_capacity")
            metadata["load_generator_saturation_suspected"] = bool(saturation_flags)
            metadata["quality_flags"] = saturation_flags
            if metrics["total_requests"] <= 0:
                raise RuntimeError("Measurement contained zero HTTP requests")
            if metrics["failed_requests"] > 0 or metrics["http_failed_rate"] > 0:
                raise RuntimeError(f"Measurement had failed requests: {metrics}")
            metadata["status"] = "completed"
            outcome = "completed"
            log_handle.write(f"Experiment completed at {utc_now()}\n")
    except KeyboardInterrupt:
        metadata["status"] = "interrupted"
        metadata["failure_reason"] = "interrupted by user"
        raise
    except Exception as exc:
        metadata["status"] = "failed"
        metadata["failure_reason"] = f"{type(exc).__name__}: {exc}"
        with log_path.open("a", encoding="utf-8") as output:
            output.write("\nFailure details:\n")
            output.write(traceback.format_exc())
    finally:
        if monitor is not None:
            try:
                monitor_errors = monitor.stop()
                if monitor_errors:
                    metadata["resource_monitor_cleanup_errors"] = monitor_errors
                    if outcome == "completed":
                        outcome = "failed"
                        metadata["status"] = "failed"
                        metadata["failure_reason"] = "resource monitor did not stop cleanly"
            except Exception as monitor_error:
                metadata["resource_monitor_cleanup_errors"] = [f"{type(monitor_error).__name__}: {monitor_error}"]
                if outcome == "completed":
                    outcome = "failed"
                    metadata["status"] = "failed"
                    metadata["failure_reason"] = "resource monitor cleanup failed"
        try:
            stop_result = run_command(
                compose_command(task["framework"], "stop", task["framework"]),
                cwd=project_root,
                env=environment_for_run(config),
                timeout_seconds=30,
                check=False,
                log=log_handle if not log_handle.closed else None,
            )
            metadata["application_stop_exit_code"] = stop_result.returncode
            if stop_result.returncode != 0 and outcome == "completed":
                outcome = "failed"
                metadata["status"] = "failed"
                metadata["failure_reason"] = "application container could not be stopped cleanly"
        except Exception as stop_error:
            metadata["application_stop_error"] = f"{type(stop_error).__name__}: {stop_error}"
            if outcome == "completed":
                outcome = "failed"
                metadata["status"] = "failed"
                metadata["failure_reason"] = "application container cleanup failed"
        metadata["finished_at_utc"] = utc_now()
        write_json(experiment_dir / "metadata.json", metadata)
        if outcome != "completed":
            failed_root.mkdir(parents=True, exist_ok=True)
            shutil.move(str(experiment_dir), str(failed_root / experiment_id))
    return outcome


def environment_for_run(config: RunnerConfig) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "APP_PORT": str(config.app_port),
            "APP_CPU_LIMIT": str(config.container_cpu_limit),
            "APP_MEMORY_LIMIT_BYTES": str(config.container_memory_limit_bytes),
            "DB_POOL_MIN_SIZE": str(config.db_pool_min_size),
            "DB_POOL_MAX_SIZE": str(config.db_pool_max_size),
            "IO_DELAY_MS": str(config.io_delay_ms),
            "CPU_ITERATIONS": str(config.cpu_iterations),
        }
    )
    return env


def build_tasks(config: RunnerConfig, *, pilot: bool, selected_frameworks: list[str] | None) -> list[dict[str, Any]]:
    frameworks = selected_frameworks or config.frameworks
    if any(framework not in config.frameworks for framework in frameworks):
        raise ValueError("--framework must select a framework enabled in the YAML configuration")
    if pilot:
        return [
            {"framework": framework, "workload": "http", "concurrency_vus": min(config.concurrency), "repetition": 1}
            for framework in frameworks
        ]
    return [
        {"framework": framework, "workload": workload, "concurrency_vus": concurrency, "repetition": repetition}
        for framework in frameworks
        for workload in config.workloads
        for concurrency in config.concurrency
        for repetition in range(1, config.repetitions + 1)
    ]


def incomplete_tasks(
    tasks: list[dict[str, Any]], config: RunnerConfig, completed: set[str]
) -> list[dict[str, Any]]:
    """Return tasks without a completed result for the supplied configuration."""
    return [task for task in tasks if task_signature(task, config) not in completed]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("experiments/experiment_config.yaml"))
    parser.add_argument("--pilot", action="store_true", help="run one HTTP pilot at the lowest concurrency per framework")
    parser.add_argument("--resume", action="store_true", help="skip completed tasks with the same configuration signature")
    parser.add_argument(
        "--retry-incomplete",
        action="store_true",
        help="run only tasks without a completed result under the original config",
    )
    parser.add_argument(
        "--measurement-duration",
        help="override measurement duration, for example 30s; use with --retry-incomplete to target only unfinished tasks",
    )
    parser.add_argument("--framework", action="append", choices=list(STACKS), help="stack to run (repeatable)")
    parser.add_argument("--dry-run", action="store_true", help="validate the config and print the scheduled task count")
    arguments = parser.parse_args(argv)
    project_root = Path(__file__).resolve().parents[1]
    config_path = arguments.config if arguments.config.is_absolute() else project_root / arguments.config
    try:
        config = load_config(config_path)
        tasks = build_tasks(config, pilot=arguments.pilot, selected_frameworks=arguments.framework)
        original_config = config
        if arguments.measurement_duration:
            config = RunnerConfig.model_validate(
                {**config.model_dump(), "measurement_duration": arguments.measurement_duration}
            )
        if arguments.retry_incomplete and arguments.pilot:
            raise ValueError("--retry-incomplete cannot be combined with --pilot")
        if arguments.measurement_duration and not arguments.retry_incomplete:
            raise ValueError("--measurement-duration must be combined with --retry-incomplete")
        if arguments.dry_run:
            print(f"Configuration valid; {len(tasks)} tasks before resume filtering.")
            return 0
        tool_versions = ensure_dependencies()
        results_root = project_root / config.results_root
        raw_root = results_root / "raw"
        failed_root = results_root / "failed"
        raw_root.mkdir(parents=True, exist_ok=True)
        with exclusive_lock(project_root / "experiments" / ".runner.lock", config.lock_timeout_seconds):
            recover_interrupted(raw_root, failed_root)
            completed, attempts = load_previous_results(raw_root, failed_root)
            if arguments.retry_incomplete:
                tasks = incomplete_tasks(tasks, original_config, completed)
                arguments.resume = True
            random.Random(config.random_seed).shuffle(tasks)
            host_metadata = collect_host_metadata()
            print(f"Docker: {tool_versions['docker']}; k6: {tool_versions['k6']}")
            print(f"Random seed: {config.random_seed}; scheduled tasks: {len(tasks)}")
            if arguments.retry_incomplete:
                print(f"Retrying incomplete tasks with {config.measurement_duration} measurements.")
            outcomes = {"completed": 0, "failed": 0, "skipped": 0}
            try:
                prepare_database(project_root, environment_for_run(config), config.health_timeout_seconds)
                for order_index, task in enumerate(tasks, start=1):
                    key = task_signature(task, config)
                    if arguments.resume and key in completed:
                        outcomes["skipped"] += 1
                        continue
                    attempt = attempts.get(key, 0) + 1
                    print(
                        f"[{order_index}/{len(tasks)}] {task['framework']} / {task['workload']} / "
                        f"{task['concurrency_vus']} VUs / repetition {task['repetition']}"
                    )
                    outcome = run_one_task(
                        project_root=project_root,
                        config=config,
                        task=task,
                        task_key=key,
                        attempt=attempt,
                        order_index=order_index,
                        tool_versions=tool_versions,
                        host_metadata=host_metadata,
                        raw_root=raw_root,
                        failed_root=failed_root,
                    )
                    outcomes[outcome] = outcomes.get(outcome, 0) + 1
                    attempts[key] = attempt
            finally:
                run_command(
                    compose_command(None, "stop", "db"),
                    cwd=project_root,
                    env=environment_for_run(config),
                    timeout_seconds=30,
                    check=False,
                )
            print(f"Run summary: {json.dumps(outcomes, sort_keys=True)}")
            return 1 if outcomes["failed"] else 0
    except KeyboardInterrupt:
        print("Runner interrupted. The current attempt is preserved for recovery.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Runner error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
