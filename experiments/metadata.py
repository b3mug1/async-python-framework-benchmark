"""Machine and application metadata collection for each run."""

from __future__ import annotations

import json
import importlib.metadata
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil

FRAMEWORK_PACKAGES = {
    "fastapi": ["fastapi", "starlette", "uvicorn"],
    "aiohttp": ["aiohttp"],
    "sanic": ["sanic", "sanic-routing"],
    "fastapi_asyncio": ["fastapi", "starlette", "uvicorn"],
    "aiohttp_uvloop": ["aiohttp", "uvloop"],
    "sanic_uvicorn": ["sanic", "sanic-routing", "uvicorn"],
}
SHARED_PACKAGES = ["asyncpg", "pydantic"]
HOST_PACKAGES = ["psutil", "PyYAML", "pandas", "numpy", "matplotlib", "scipy", "pytest"]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def git_commit(project_root: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=project_root,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = result.stdout.strip()
    return value or None


def git_worktree_clean(project_root: Path) -> bool | None:
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=normal"],
            cwd=project_root,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return not result.stdout.strip()


def collect_host_metadata() -> dict[str, Any]:
    cpu_model = platform.processor() or None
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                cpu_model = str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip() or cpu_model
        except (OSError, ImportError):
            pass
    if not cpu_model and Path("/proc/cpuinfo").exists():
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith(("model name", "hardware")) and ":" in line:
                cpu_model = line.split(":", 1)[1].strip()
                break
    return {
        "timestamp_utc": utc_now(),
        "operating_system": platform.platform(),
        "python_version_host": platform.python_version(),
        "cpu_model": cpu_model,
        "logical_cpu_count": psutil.cpu_count(logical=True),
        "physical_cpu_count": psutil.cpu_count(logical=False),
        "ram_bytes": psutil.virtual_memory().total,
    }


def collect_host_dependency_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for package in HOST_PACKAGES:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return versions


def application_metadata_command(framework: str) -> list[str]:
    packages = FRAMEWORK_PACKAGES[framework] + SHARED_PACKAGES
    script = (
        "import importlib.metadata as m, json, platform; "
        f"names = {packages!r}; "
        "versions = {name: m.version(name) for name in names}; "
        "print(json.dumps({'python_version': platform.python_version(), 'dependency_versions': versions}))"
    )
    return ["docker", "compose", "exec", "-T", framework, "python", "-c", script]


def parse_application_metadata(stdout: str) -> dict[str, Any]:
    try:
        data = json.loads(stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError) as exc:
        raise ValueError("Could not parse application dependency metadata") from exc
    if "python_version" not in data or "dependency_versions" not in data:
        raise ValueError("Application metadata response is incomplete")
    return data
