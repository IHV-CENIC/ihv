"""Type-check every tracked first-party Python source outside the test suite."""

from __future__ import annotations

from pathlib import Path
import os
import subprocess
import sys

from dev.python_sources import tracked_python_paths


_REPO_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    """Run Mypy with the repository source inventory and propagate its exit status."""

    paths = tracked_python_paths(_REPO_ROOT, include_tests=False)
    if not paths:
        raise RuntimeError("No tracked first-party Python sources found")
    groups: dict[str, list[str]] = {"main": [], "dagster": [], "gis": []}
    for path in paths:
        relative = path.relative_to(_REPO_ROOT).as_posix()
        if relative.startswith("ingestion/dagster/diagnostics/"):
            runtime = "dagster"
        elif relative == "ingestion/diagnostics/map_matching/audit_live_report.py":
            runtime = "gis"
        else:
            runtime = "main"
        groups[runtime].append(relative)
    status = 0
    for runtime, sources in groups.items():
        if not sources:
            continue
        executable = sys.executable
        options: list[str] = []
        if runtime == "dagster":
            executable = os.environ.get(
                "DAGSTER_PYTHON", str(_REPO_ROOT / "map/.venv/bin/python")
            )
            # The main group checks shared owners; diagnostics use the Dagster runtime.
            options = ["--follow-imports=silent"]
        elif runtime == "gis":
            default_gis_python = Path(sys.base_prefix) / "bin/python3"
            if not default_gis_python.is_file():
                default_gis_python = default_gis_python.with_name(
                    f"python{sys.version_info.major}.{sys.version_info.minor}"
                )
            gis_python = os.environ.get("GIS_PYTHON", str(default_gis_python))
            options = ["--python-executable", gis_python, "--follow-untyped-imports"]
        result = subprocess.run(
            [executable, "-m", "mypy", "--explicit-package-bases", *options, *sources],
            cwd=_REPO_ROOT,
            check=False,
        )
        status = status or result.returncode
    return status


if __name__ == "__main__":
    raise SystemExit(main())
