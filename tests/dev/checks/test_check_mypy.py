"""Ensure the repository type gate checks the complete maintained source inventory."""

from __future__ import annotations

from pathlib import Path
import subprocess
import os

from dev.checks import check_mypy
from tests.support.shell_script_test_support import write_executable


def test_mypy_checks_sources_and_propagates_failure(tmp_path, monkeypatch) -> None:
    """A tracked source cannot disappear from the gate because of its subsystem."""

    for name in ("GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(name, raising=False)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    paths = ["app.py", "map/worker.py", "tests/test_app.py", "reference/vendor.py"]
    for name in paths:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("pass\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    monkeypatch.setattr(check_mypy, "_REPO_ROOT", tmp_path)
    real_run = subprocess.run
    calls = []

    def run(command, **kwargs):
        """Retain real Git discovery and capture only the Mypy process."""

        if command[0] == "git":
            return real_run(command, **kwargs)
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr(check_mypy.subprocess, "run", run)
    assert check_mypy.main() == 1
    command, options = calls[0]
    assert command[:4] == [check_mypy.sys.executable, "-m", "mypy", "--explicit-package-bases"]
    assert command[4] == "--cache-dir"
    assert set(command[6:]) == {"app.py", str(Path("map/worker.py"))}
    assert options["cwd"] == tmp_path


def test_mypy_uses_each_runtime_and_checks_all_groups(tmp_path, monkeypatch) -> None:
    """Runtime-specific diagnostics remain checked even when the main group fails."""

    relative_paths = [
        "common/example.py",
        "ingestion/dagster/diagnostics/startup/verify_retries.py",
        "ingestion/diagnostics/map_matching/audit_live_report.py",
    ]
    monkeypatch.setattr(check_mypy, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(
        check_mypy,
        "tracked_python_paths",
        lambda *args, **kwargs: [tmp_path / path for path in relative_paths],
    )
    monkeypatch.setenv("DAGSTER_PYTHON", "/dagster/python")
    monkeypatch.setenv("GIS_PYTHON", "/gis/python")
    calls = []

    def run(command, **kwargs):
        """Record every runtime and fail the first group."""

        calls.append(command)
        return subprocess.CompletedProcess(command, 1 if len(calls) == 1 else 0)

    monkeypatch.setattr(check_mypy.subprocess, "run", run)
    assert check_mypy.main() == 1
    assert len(calls) == 3
    assert [command[-1] for command in calls] == relative_paths
    assert calls[1][0] == "/dagster/python"
    assert calls[2][calls[2].index("--python-executable") + 1] == "/gis/python"


def test_mypy_cache_isolation_follows_runtime_and_target_interpreter(tmp_path, monkeypatch):
    """Cached native imports cannot leak between environments or survive a target switch."""
    paths = [
        "common/example.py",
        "ingestion/dagster/diagnostics/startup/verify_retries.py",
        "ingestion/diagnostics/map_matching/audit_live_report.py",
    ]
    monkeypatch.setattr(check_mypy, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(
        check_mypy, "tracked_python_paths", lambda *a, **kw: [tmp_path / p for p in paths]
    )
    cache = tmp_path / "requested cache"
    monkeypatch.setenv("MYPY_CACHE_DIR", str(cache))
    monkeypatch.setenv("DAGSTER_PYTHON", "/dagster/python")
    monkeypatch.setenv("GIS_PYTHON", "/gis/first/python")
    calls = []

    def run(command, **kwargs):
        """Capture actual compiler invocations without running a second repository gate."""
        calls.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(check_mypy.subprocess, "run", run)
    assert check_mypy.main() == 0
    first = [Path(c[c.index("--cache-dir") + 1]) for c in calls]
    assert len(set(first)) == 3
    assert all(p.is_relative_to(cache) for p in first)
    calls.clear()
    assert check_mypy.main() == 0
    assert [Path(c[c.index("--cache-dir") + 1]) for c in calls] == first
    calls.clear()
    monkeypatch.setenv("GIS_PYTHON", "/gis/second/python")
    assert check_mypy.main() == 0
    second = [Path(c[c.index("--cache-dir") + 1]) for c in calls]
    assert second[:2] == first[:2]
    assert second[2] != first[2]
    assert [c[-1] for c in calls] == paths


def test_mypy_retains_explicit_cache_disabling(tmp_path, monkeypatch):
    """A caller can disable caching without creating a directory below the null device."""
    monkeypatch.setattr(check_mypy, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(
        check_mypy, "tracked_python_paths", lambda *a, **kw: [tmp_path / "a.py"]
    )
    monkeypatch.setenv("MYPY_CACHE_DIR", os.devnull)
    commands = []

    def run(command, **kwargs):
        """Capture the public compiler command and retain its successful exit."""
        commands.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(check_mypy.subprocess, "run", run)
    assert check_mypy.main() == 0
    assert commands[0][commands[0].index("--cache-dir") + 1] == os.devnull


def test_mypy_cache_follows_path_selected_interpreter(tmp_path, monkeypatch):
    """A bare GIS command follows the executable selected by the effective PATH."""
    monkeypatch.setattr(check_mypy, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(
        check_mypy,
        "tracked_python_paths",
        lambda *a, **kw: [
            tmp_path / "ingestion/diagnostics/map_matching/audit_live_report.py"
        ],
    )
    monkeypatch.setenv("GIS_PYTHON", "gis-python")
    commands = []

    def run(command, **kwargs):
        """Capture the compiler command without launching a synthetic interpreter."""
        commands.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(check_mypy.subprocess, "run", run)
    for folder in ("first", "second"):
        directory = tmp_path / folder
        directory.mkdir()
        executable = directory / "gis-python"
        write_executable(executable, "#!/bin/sh\nexit 0\n")
        monkeypatch.setenv("PATH", str(directory))
        assert check_mypy.main() == 0
    caches = [c[c.index("--cache-dir") + 1] for c in commands]
    assert caches[0] != caches[1]
