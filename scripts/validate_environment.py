"""Report local prerequisites without modifying the machine or project."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

REQUIRED_MODULES = [
    "fastapi",
    "aiohttp",
    "sanic",
    "asyncpg",
    "pydantic",
    "yaml",
    "psutil",
    "pytest",
    "pandas",
    "numpy",
    "matplotlib",
    "scipy",
]


def check_command(command: list[str], cwd: Path) -> tuple[bool, str]:
    try:
        result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    output = (result.stdout or result.stderr).strip().splitlines()
    return result.returncode == 0, output[0] if output else f"exit code {result.returncode}"


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    issues: list[str] = []
    print(f"Python: {sys.version.split()[0]}")
    if sys.version_info[:2] != (3, 12):
        issues.append("Use CPython 3.12.x for a common runtime across all application containers.")
    for module in REQUIRED_MODULES:
        available = importlib.util.find_spec(module) is not None
        print(f"Python package {module}: {'available' if available else 'missing'}")
        if not available:
            issues.append(f"Install project dependencies; missing import {module}.")
    missing_lock_artifacts = [
        name
        for name in ("uv.lock", "requirements-runtime.lock.txt")
        if not (root / name).is_file()
    ]
    if missing_lock_artifacts:
        for artifact in missing_lock_artifacts:
            issues.append(f"The reproducibility artifact {artifact} is missing.")
        commands = [["uv", "--version"]]
    else:
        print("Dependency lock artifacts: available")
        commands = []
    commands.extend(
        [
            ["docker", "compose", "version"],
            ["docker", "info"],
            ["k6", "version"],
        ]
    )
    for command in commands:
        available, detail = check_command(command, root)
        print(f"{' '.join(command)}: {'available' if available else 'unavailable'} ({detail})")
        if not available:
            issues.append(f"Required tool is unavailable: {' '.join(command)}")
    if not shutil.which("git"):
        print("git: unavailable (commit metadata will be null)")
    if issues:
        print("\nEnvironment needs attention:")
        for issue in issues:
            print(f"- {issue}")
        return 1
    print("Environment prerequisites are available.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
