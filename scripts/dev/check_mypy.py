"""Type-check every tracked first-party Python source outside the test suite."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

from scripts.dev.audit_python_maintainability import _tracked_python_paths


_REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    """Run Mypy with the repository source inventory and propagate its exit status."""

    paths = _tracked_python_paths(_REPO_ROOT, include_tests=False)
    if not paths:
        raise RuntimeError("No tracked first-party Python sources found")
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "mypy",
            "--explicit-package-bases",
            *(str(path.relative_to(_REPO_ROOT)) for path in paths),
        ],
        cwd=_REPO_ROOT,
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
