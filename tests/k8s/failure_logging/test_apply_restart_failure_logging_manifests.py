"""The restart failure-logging helper applies committed manifests, never working files."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
from typing import Any

import pytest

from tests.support.git_repository_support import isolated_git_repository
from tests.support.shell_script_test_support import (
    recorded_kubectl_calls,
    write_recording_kubectl,
)

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = "k8s/failure_logging/apply_restart_failure_logging_manifests.sh"
READER = "k8s/dev/apply_committed.py"
RESTART = [
    "storage/k8s/cephfs-webdav-restart.yaml",
    "notebooks/k8s/jhub-proxy-restart.yaml",
    "ingestion/deploy/dagster/k8s/dagster-restart.yaml",
    "ingestion/deploy/dagster/k8s/dagster-webdav-restart.yaml",
    "map/k8s/stac-api-restart.yaml",
]
RBAC = "notebooks/k8s/failure-log-validation.rbac.yaml"
VALIDATION = "notebooks/k8s/failure-log-validation-restart.job.yaml"
APPLY = ["-n", "ihv-cenic", "apply", "-f", "-"]
DELETE = [
    "-n",
    "ihv-cenic",
    "delete",
    "job",
    "failure-log-validation-restart",
    "--ignore-not-found=true",
]


def manifest(path: str) -> str:
    """Return a small manifest named after its file."""

    return f"kind: ConfigMap\nmetadata:\n  name: {Path(path).stem}\n"


def run_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, uncommitted: str | None = None
) -> tuple[subprocess.CompletedProcess[str], list[dict[str, Any]]]:
    """Commit the helper with its manifests, edit two working files, and run it.

    The working copy of the first restart manifest and of the validation Job differs from the
    commit. ``uncommitted`` names a file that the commit leaves out.

    Returns:
        The result of the helper and the calls of the fake kubectl.
    """

    files = {SCRIPT: (ROOT / SCRIPT).read_text(), READER: (ROOT / READER).read_text()}
    files |= {path: manifest(path) for path in [*RESTART, RBAC, VALIDATION]}
    root = isolated_git_repository(monkeypatch)(tmp_path / "repo", files)
    if uncommitted:
        subprocess.run(
            ["git", "-C", str(root), "rm", "-q", "--cached", uncommitted], check=True
        )
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid"]
    subprocess.run(["git", "-C", str(root), *identity, "commit", "-q", "-m", "m"], check=True)
    for path in (RESTART[0], VALIDATION):
        (root / path).write_text("kind: Secret\n")
    record = tmp_path / "kubectl"
    commands = write_recording_kubectl(record)
    result = subprocess.run(
        ["bash", str(root / SCRIPT)],
        env={**os.environ, "PATH": f"{commands}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        check=False,
    )
    return result, recorded_kubectl_calls(record)


def test_each_manifest_goes_live_as_head_holds_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The five restart manifests, the RBAC, and the Job go live from the commit, in order."""

    result, calls = run_helper(tmp_path, monkeypatch)

    assert result.returncode == 0, result.stderr
    expected: list[dict[str, Any]] = [
        {"args": APPLY, "stdin": manifest(path)} for path in [*RESTART, RBAC]
    ]
    expected += [
        {"args": DELETE, "stdin": None},
        {"args": APPLY, "stdin": manifest(VALIDATION)},
    ]
    assert calls == expected
    assert f"Warning: the working file {RESTART[0]} differs from " in result.stderr
    assert f"Warning: the working file {VALIDATION} differs from " in result.stderr


def test_an_uncommitted_job_manifest_keeps_the_old_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The helper reads the Job manifest before the delete, so a failed read keeps the Job."""

    result, calls = run_helper(tmp_path, monkeypatch, uncommitted=VALIDATION)

    assert result.returncode == 2
    assert f"{VALIDATION} is not in " in result.stderr
    assert DELETE not in [call["args"] for call in calls]


def test_an_uncommitted_restart_manifest_applies_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The helper reads the five restart manifests before the first apply."""

    result, calls = run_helper(tmp_path, monkeypatch, uncommitted=RESTART[-1])

    assert result.returncode == 2
    assert calls == []
