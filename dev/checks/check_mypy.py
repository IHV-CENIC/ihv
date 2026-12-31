"""Type-check every tracked first-party Python source outside the test suite."""

from __future__ import annotations

from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys

from dev.tools.python_sources import tracked_python_paths


_REPO_ROOT = Path(__file__).resolve().parents[2]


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
    cache_root = Path(os.environ.get("MYPY_CACHE_DIR", str(_REPO_ROOT / ".mypy_cache")))
    if not cache_root.is_absolute() and cache_root != Path(os.devnull):
        cache_root = _REPO_ROOT / cache_root
    for runtime, sources in groups.items():
        if not sources:
            continue
        executable = sys.executable
        target_executable = executable
        options: list[str] = []
        if runtime == "dagster":
            executable = os.environ.get(
                "DAGSTER_PYTHON", str(_REPO_ROOT / "map/.venv/bin/python")
            )
            target_executable = executable
            # The main group checks shared owners; diagnostics use the Dagster runtime.
            options = ["--follow-imports=silent"]
        elif runtime == "gis":
            default_gis_python = Path(sys.base_prefix) / "bin/python3"
            if not default_gis_python.is_file():
                default_gis_python = default_gis_python.with_name(
                    f"python{sys.version_info.major}.{sys.version_info.minor}"
                )
            gis_python = os.environ.get("GIS_PYTHON", str(default_gis_python))
            target_executable = gis_python
            options = ["--python-executable", gis_python, "--follow-untyped-imports"]
        search_path = os.pathsep.join(
            str(Path(entry) if Path(entry).is_absolute() else _REPO_ROOT / entry)
            for entry in os.get_exec_path()
        )
        locations: list[str] = []
        for name in (executable, target_executable):
            selected = (
                shutil.which(name, path=search_path) if not os.path.dirname(name) else name
            )
            path = Path(selected or name)
            if not path.is_absolute():
                path = _REPO_ROOT / path
            locations.extend((str(path), str(path.resolve())))
        identity = "\0".join(locations)
        digest = hashlib.sha256(identity.encode()).hexdigest()[:16]
        cache = (
            cache_root
            if cache_root == Path(os.devnull)
            else cache_root / f"{runtime}-{digest}"
        )
        result = subprocess.run(
            [
                executable,
                "-m",
                "mypy",
                "--explicit-package-bases",
                "--cache-dir",
                str(cache),
                *options,
                *sources,
            ],
            cwd=_REPO_ROOT,
            check=False,
        )
        status = status or result.returncode
    return status


if __name__ == "__main__":
    raise SystemExit(main())
