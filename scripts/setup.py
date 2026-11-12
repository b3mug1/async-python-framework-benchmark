"""Install the project and development dependencies from the verified uv lock."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    if sys.version_info[:2] != (3, 12):
        print(
            f"Python 3.12 is required for the common benchmark runtime; found {sys.version.split()[0]}.",
            file=sys.stderr,
        )
        return 2
    if not (project_root / "uv.lock").is_file():
        print("Run scripts/lock_dependencies.py before installing the environment.", file=sys.stderr)
        return 2
    uv = shutil.which("uv")
    if uv is None:
        print("uv is required; install it before creating the locked environment.", file=sys.stderr)
        return 2
    result = subprocess.run([uv, "sync", "--locked"], cwd=project_root, check=False)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
