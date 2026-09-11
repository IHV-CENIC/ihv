"""Ensure the repository type gate checks the complete maintained source inventory."""

from __future__ import annotations

from pathlib import Path
import subprocess

from dev import check_mypy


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
    assert set(command[4:]) == {"app.py", str(Path("map/worker.py"))}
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
        "_tracked_python_paths",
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
