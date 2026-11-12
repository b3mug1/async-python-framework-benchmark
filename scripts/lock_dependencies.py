"""Resolve and export the project's Python 3.12 dependency lock with uv."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    uv = shutil.which("uv")
    if uv is None:
        print("uv is required to create the transitive dependency lock.", file=sys.stderr)
        return 2

    commands = [
        [uv, "lock", "--python", "3.12"],
        [uv, "lock", "--check"],
        [
            uv,
            "export",
            "--format",
            "requirements.txt",
            "--no-dev",
            "--no-emit-project",
            "--locked",
            "--output-file",
            "requirements-runtime.lock.txt",
        ],
    ]
    for command in commands:
        print("Running:", " ".join(command))
        try:
            result = subprocess.run(command, cwd=project_root, check=False)
        except OSError as exc:
            print(f"Unable to run uv: {exc}", file=sys.stderr)
            return 2
        if result.returncode:
            return result.returncode

    lockfile = project_root / "uv.lock"
    runtime_export = project_root / "requirements-runtime.lock.txt"
    if not lockfile.is_file() or not runtime_export.is_file():
        print("uv did not produce both expected lock artifacts.", file=sys.stderr)
        return 2
    print("Created uv.lock and requirements-runtime.lock.txt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
