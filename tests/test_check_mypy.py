"""Ensure the repository type gate checks the complete maintained source inventory."""

from __future__ import annotations

from pathlib import Path
import subprocess

from scripts.dev import check_mypy


def test_mypy_checks_sources_and_propagates_failure(tmp_path, monkeypatch) -> None:
    """A tracked source cannot disappear from the gate because of its subsystem."""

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
