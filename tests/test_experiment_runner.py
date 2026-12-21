from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from experiments import runner


def valid_config() -> runner.RunnerConfig:
    return runner.RunnerConfig.model_validate(
        {
            "random_seed": 7,
            "base_url": "http://127.0.0.1:8000",
            "app_port": 8000,
            "warmup_duration": "1s",
            "measurement_duration": "2s",
            "repetitions": 2,
            "concurrency": [1, 10],
            "frameworks": ["fastapi", "aiohttp", "sanic"],
            "workloads": ["http", "json", "io_bound", "database", "cpu_bound"],
            "health_timeout_seconds": 10,
            "process_timeout_seconds": 60,
            "resource_interval_seconds": 1,
            "lock_timeout_seconds": 0,
            "load_generator_saturation_threshold_percent": 90,
            "host_saturation_threshold_percent": 95,
            "results_root": "results",
            "container_cpu_limit": 2.0,
            "container_memory_limit_bytes": 1_073_741_824,
            "db_pool_min_size": 1,
            "db_pool_max_size": 2,
            "io_delay_ms": 30,
            "cpu_iterations": 10_000,
        }
    )


def summary() -> dict[str, Any]:
    return {
        "metrics": {
            "http_reqs": {"values": {"count": 100, "rate": 50.0}},
            "http_req_duration": {
                "values": {"avg": 10.0, "med": 9.0, "p(95)": 20.0, "p(99)": 25.0}
            },
            "checks": {"values": {"passes": 100, "fails": 0}},
            "http_req_failed": {"values": {"rate": 0.0}},
        }
    }


def flat_summary() -> dict[str, Any]:
    """Model the flat metric objects emitted by current k6 summary exports."""
    return {
        "metrics": {
            "http_reqs": {"count": 42, "rate": 21.0},
            "http_req_duration": {"avg": 10.0, "med": 9.0, "p(95)": 20.0, "p(99)": 25.0},
            "checks": {"passes": 42, "fails": 0, "value": 1.0},
            "http_req_failed": {"passes": 0, "fails": 42, "value": 0.0},
        }
    }


def test_config_is_validated_and_task_count_matches_full_design() -> None:
    config = runner.load_config(Path(__file__).parents[1] / "experiments" / "experiment_config.yaml")
    tasks = runner.build_tasks(config, pilot=False, selected_frameworks=None)
    assert len(tasks) == 3 * 5 * 5 * 5
    assert len(runner.build_tasks(config, pilot=True, selected_frameworks=None)) == 3


def test_invalid_config_rejects_duplicate_concurrency_levels() -> None:
    with pytest.raises(ValueError):
        runner.RunnerConfig.model_validate({**valid_config().model_dump(), "concurrency": [1, 1]})


def test_k6_summary_uses_run_level_metrics(tmp_path: Path) -> None:
    path = tmp_path / "summary.json"
    path.write_text(json.dumps(summary()), encoding="utf-8")
    metrics = runner.metrics_from_summary(path)
    assert metrics["total_requests"] == 100
    assert metrics["successful_requests"] == 100
    assert metrics["requests_per_second"] == 50.0
    assert metrics["p99_latency_ms"] == 25.0


def test_k6_flat_summary_format_is_supported(tmp_path: Path) -> None:
    path = tmp_path / "summary.json"
    path.write_text(json.dumps(flat_summary()), encoding="utf-8")
    metrics = runner.metrics_from_summary(path)
    assert metrics["total_requests"] == 42
    assert metrics["successful_requests"] == 42
    assert metrics["requests_per_second"] == 21.0
    assert metrics["http_failed_rate"] == 0.0


def test_k6_p99_falls_back_to_raw_samples_when_summary_omits_it(tmp_path: Path) -> None:
    summary_path = tmp_path / "summary.json"
    summary_data = summary()
    del summary_data["metrics"]["http_req_duration"]["values"]["p(99)"]
    summary_path.write_text(json.dumps(summary_data), encoding="utf-8")
    raw_path = tmp_path / "raw.json"
    raw_path.write_text(
        "\n".join(
            json.dumps(
                {
                    "type": "Point",
                    "metric": "http_req_duration",
                    "data": {"value": value},
                }
            )
            for value in [1, 2, 3, 4, 5]
        ),
        encoding="utf-8",
    )

    metrics = runner.metrics_from_summary(summary_path, raw_path)

    assert metrics["p99_latency_ms"] == pytest.approx(4.96)
    assert metrics["p99_source"] == "k6_raw_empirical_linear"


def test_k6_command_configures_closed_loop_workload() -> None:
    command = runner.build_k6_command(
        script=Path("benchmarks/http.js"),
        base_url="http://127.0.0.1:8000",
        duration="60s",
        vus=50,
        config=valid_config(),
        summary_path=Path("summary.json"),
    )
    assert "VUS=50" in command
    assert "DURATION=60s" in command
    script = (Path(__file__).parents[1] / "benchmarks" / "config.js").read_text(encoding="utf-8")
    assert 'executor: "constant-vus"' in script
    assert '"p(99)"' in script
    assert "constant-arrival-rate" not in script
    cpu_command = runner.build_k6_command(
        script=Path("benchmarks/cpu_bound.js"),
        base_url="http://127.0.0.1:8000",
        duration="60s",
        vus=1,
        config=valid_config(),
        summary_path=Path("cpu-summary.json"),
    )
    assert f"CPU_DIGEST={runner.expected_cpu_digest(10_000)}" in cpu_command


def test_failed_experiment_is_saved_separately(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project_root = tmp_path / "project"
    (project_root / "experiments").mkdir(parents=True)
    raw_root = project_root / "results" / "raw"
    failed_root = project_root / "results" / "failed"
    raw_root.mkdir(parents=True)
    config = valid_config()

    def fake_command(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if "up" in command:
            raise RuntimeError("simulated Docker startup failure")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(runner, "run_command", fake_command)
    monkeypatch.setattr(runner, "git_commit", lambda _: None)
    outcome = runner.run_one_task(
        project_root=project_root,
        config=config,
        task={"framework": "fastapi", "workload": "http", "concurrency_vus": 1, "repetition": 1},
        task_key="failed-key",
        attempt=1,
        order_index=1,
        tool_versions={"docker": "Docker test", "k6": "k6 test"},
        host_metadata={"cpu_model": None},
        raw_root=raw_root,
        failed_root=failed_root,
    )
    assert outcome == "failed"
    failed_metadata = list(failed_root.glob("experiment_*/metadata.json"))
    assert len(failed_metadata) == 1
    assert json.loads(failed_metadata[0].read_text(encoding="utf-8"))["status"] == "failed"
    assert list(raw_root.glob("experiment_*")) == []


def test_successful_runner_attempt_saves_unique_results(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project_root = tmp_path / "project"
    (project_root / "experiments").mkdir(parents=True)
    raw_root = project_root / "results" / "raw"
    failed_root = project_root / "results" / "failed"
    raw_root.mkdir(parents=True)
    config = valid_config()

    class FakeMonitor:
        def __init__(self, container_id: str, database_id: str, output_path: Path, interval: float) -> None:
            self.output_path = output_path

        def start(self) -> None:
            self.output_path.write_text(
                "timestamp_utc,app_docker_cpu_percent,app_memory_bytes,database_docker_cpu_percent,"
                "database_memory_bytes,host_cpu_percent,host_memory_used_bytes,"
                "load_generator_cpu_percent,load_generator_rss_bytes\n"
                "2026-01-01T00:00:00+00:00,10,20971520,5,31457280,20,100000000,2,10000000\n",
                encoding="utf-8",
            )

        def set_load_generator_pid(self, process_id: int) -> None:
            return None

        def stop(self) -> list[str]:
            return []

    def fake_command(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        stdout = ""
        if command and command[0] == "k6":
            summary_path = Path(command[command.index("--summary-export") + 1])
            summary_path.write_text(json.dumps(summary()), encoding="utf-8")
        if len(command) > 2 and command[2] == "exec":
            stdout = json.dumps(
                {
                    "python_version": "3.12.16",
                    "dependency_versions": {"fastapi": "0.162.4", "starlette": "1.0.0", "uvicorn": "0.54.0", "asyncpg": "0.32.0", "pydantic": "2.14.3"},
                }
            )
        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr="")

    def fake_k6(
        command: list[str], *, monitor: FakeMonitor, **kwargs: Any
    ) -> None:
        monitor.set_load_generator_pid(123)
        summary_path = Path(command[command.index("--summary-export") + 1])
        summary_path.write_text(json.dumps(summary()), encoding="utf-8")
        raw_arg = next((part for part in command if part.startswith("json=")), None)
        if raw_arg:
            Path(raw_arg.removeprefix("json=")).write_text("{}\n", encoding="utf-8")

    monkeypatch.setattr(runner, "run_command", fake_command)
    monkeypatch.setattr(runner, "run_monitored_k6", fake_k6)
    monkeypatch.setattr(runner, "wait_for_health", lambda *_: None)
    monkeypatch.setattr(runner, "read_runtime", lambda *_: {"event_loop": "uvloop", "event_loop_class": "uvloop.Loop"})
    monkeypatch.setattr(runner, "framework_container_id", lambda *_: "app-id")
    monkeypatch.setattr(runner, "database_container_id", lambda *_: "db-id")
    monkeypatch.setattr(runner, "ResourceMonitor", FakeMonitor)
    monkeypatch.setattr(runner, "git_commit", lambda _: None)

    task = {"framework": "fastapi", "workload": "http", "concurrency_vus": 1, "repetition": 1}
    for attempt in (1, 2):
        outcome = runner.run_one_task(
            project_root=project_root,
            config=config,
            task=task,
            task_key="repeatable-task",
            attempt=attempt,
            order_index=attempt,
            tool_versions={"docker": "Docker test", "k6": "k6 test"},
            host_metadata={"cpu_model": "test CPU"},
            raw_root=raw_root,
            failed_root=failed_root,
        )
        assert outcome == "completed"

    folders = sorted(raw_root.glob("experiment_*"))
    assert len(folders) == 2
    assert folders[0].name != folders[1].name
    assert all(json.loads((folder / "metadata.json").read_text(encoding="utf-8"))["status"] == "completed" for folder in folders)
    assert len(list(failed_root.glob("experiment_*"))) == 0


def test_completed_results_are_never_overwritten_on_resume(tmp_path: Path) -> None:
    raw_root = tmp_path / "raw"
    failed_root = tmp_path / "failed"
    for index, status in enumerate(("completed", "failed"), start=1):
        folder = raw_root / f"experiment_{index}"
        folder.mkdir(parents=True)
        (folder / "metadata.json").write_text(
            json.dumps({"task_key": "same-task", "status": status}),
            encoding="utf-8",
        )
    completed, attempts = runner.load_previous_results(raw_root, failed_root)
    assert completed == {"same-task"}
    assert attempts["same-task"] == 2
    task = {"framework": "fastapi", "workload": "http", "concurrency_vus": 1, "repetition": 1}
    signature = runner.task_signature(
        task,
        valid_config(),
    )
    changed_signature = runner.task_signature(
        {"framework": "fastapi", "workload": "http", "concurrency_vus": 1, "repetition": 1},
        valid_config().model_copy(update={"measurement_duration": "3s"}),
    )
    assert len(signature) == 64
    assert signature != changed_signature


def test_control_config_schedules_every_stack() -> None:
    config = runner.load_config(Path(__file__).parents[1] / "experiments" / "control_config.yaml")
    assert set(config.frameworks) == set(runner.STACKS)
    assert config.results_root == "results_control"
    tasks = runner.build_tasks(config, pilot=False, selected_frameworks=None)
    assert len(tasks) == 6 * 3 * 3 * 5


def test_each_control_stack_changes_exactly_one_factor() -> None:
    baselines = {spec["base_framework"]: spec for spec in runner.STACKS.values() if spec["role"] == "baseline"}
    for stack, spec in runner.STACKS.items():
        if spec["role"] != "control":
            continue
        baseline = baselines[spec["base_framework"]]
        changed = [factor for factor in ("server", "event_loop") if spec[factor] != baseline[factor]]
        assert len(changed) == 1, stack


def test_every_stack_has_a_compose_service_and_metadata_packages() -> None:
    import yaml

    from experiments.metadata import FRAMEWORK_PACKAGES

    compose = yaml.safe_load((Path(__file__).parents[1] / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    for stack, spec in runner.STACKS.items():
        assert services[stack]["profiles"] == [stack]
        assert spec["base_framework"] in FRAMEWORK_PACKAGES[stack]
        environment = services[stack]["environment"]
        if spec["role"] == "control":
            assert environment.get("EVENT_LOOP") or environment.get("APP_SERVER"), stack
        else:
            assert "EVENT_LOOP" not in environment and "APP_SERVER" not in environment


def test_runtime_mismatch_rejects_the_run() -> None:
    runner.verify_runtime("aiohttp_uvloop", {"event_loop": "uvloop"})
    with pytest.raises(RuntimeError, match="must run on uvloop"):
        runner.verify_runtime("aiohttp_uvloop", {"event_loop": "asyncio"})
    with pytest.raises(RuntimeError):
        runner.verify_runtime("fastapi_asyncio", {"event_loop": "uvloop"})
