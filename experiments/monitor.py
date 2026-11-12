"""Docker resource sampling for the selected application container."""

from __future__ import annotations

import csv
import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

_MEMORY_UNITS = {
    "B": 1,
    "KB": 1000,
    "KIB": 1024,
    "MB": 1000**2,
    "MIB": 1024**2,
    "GB": 1000**3,
    "GIB": 1024**3,
    "TB": 1000**4,
    "TIB": 1024**4,
}


def parse_bytes(value: str) -> int:
    match = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]+)\s*", value)
    if not match:
        raise ValueError(f"Unrecognized Docker memory value: {value!r}")
    unit = match.group(2).upper()
    if unit not in _MEMORY_UNITS:
        raise ValueError(f"Unsupported Docker memory unit: {unit}")
    return int(float(match.group(1)) * _MEMORY_UNITS[unit])


class ResourceMonitor:
    def __init__(
        self,
        container_id: str,
        database_container_id: str,
        output_path: Path,
        interval_seconds: float,
    ) -> None:
        self.container_id = container_id
        self.database_container_id = database_container_id
        self.output_path = output_path
        self.interval_seconds = interval_seconds
        self.errors: list[str] = []
        self._load_generator_pid: int | None = None
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._sample, name="docker-resource-monitor", daemon=True)

    def start(self) -> None:
        psutil.cpu_percent(interval=None)
        self._thread.start()

    def set_load_generator_pid(self, process_id: int) -> None:
        self._load_generator_pid = process_id

    def stop(self) -> list[str]:
        self._stop_event.set()
        self._thread.join(timeout=max(5.0, self.interval_seconds + 2.0))
        if self._thread.is_alive():
            self.errors.append("resource monitor did not stop within the timeout")
        return self.errors

    def _sample(self) -> None:
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        with self.output_path.open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(
                output,
                fieldnames=[
                    "timestamp_utc",
                    "app_docker_cpu_percent",
                    "app_memory_bytes",
                    "database_docker_cpu_percent",
                    "database_memory_bytes",
                    "host_cpu_percent",
                    "host_memory_used_bytes",
                    "load_generator_cpu_percent",
                    "load_generator_rss_bytes",
                ],
            )
            writer.writeheader()
            while not self._stop_event.is_set():
                try:
                    app_cpu, app_memory = self._docker_stats(self.container_id)
                    db_cpu, db_memory = self._docker_stats(self.database_container_id)
                    process_cpu, process_memory = self._load_generator_stats()
                    writer.writerow(
                        {
                            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                            "app_docker_cpu_percent": app_cpu,
                            "app_memory_bytes": app_memory,
                            "database_docker_cpu_percent": db_cpu,
                            "database_memory_bytes": db_memory,
                            "host_cpu_percent": psutil.cpu_percent(interval=None),
                            "host_memory_used_bytes": psutil.virtual_memory().used,
                            "load_generator_cpu_percent": process_cpu,
                            "load_generator_rss_bytes": process_memory,
                        }
                    )
                    output.flush()
                except (OSError, subprocess.SubprocessError, ValueError, IndexError) as exc:
                    self.errors.append(f"{type(exc).__name__}: {exc}")
                    break
                self._stop_event.wait(self.interval_seconds)

    def _docker_stats(self, container_id: str) -> tuple[float, int]:
        result = subprocess.run(
            [
                "docker",
                "stats",
                "--no-stream",
                "--format",
                "{{.CPUPerc}},{{.MemUsage}}",
                container_id,
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=max(5.0, self.interval_seconds * 3),
        )
        line = result.stdout.strip().splitlines()[-1]
        cpu_text, memory_text = line.split(",", 1)
        memory_used = memory_text.split("/", 1)[0].strip()
        return float(cpu_text.strip().rstrip("%")), parse_bytes(memory_used)

    def _load_generator_stats(self) -> tuple[float | None, int | None]:
        if self._load_generator_pid is None:
            return None, None
        try:
            process = psutil.Process(self._load_generator_pid)
            cpu_percent = process.cpu_percent(interval=None) / max(psutil.cpu_count(logical=True) or 1, 1)
            return cpu_percent, process.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
            return None, None
