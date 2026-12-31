"""Apply a CronJob manifest without changing the suspended state of the live CronJob."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess

import pytest
import yaml

from tests.support.git_repository_support import GitRepository, isolated_git_repository
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "k8s/jobs/apply_keeping_suspend.sh"
MANIFEST = """apiVersion: batch/v1
kind: CronJob
metadata:
  name: demo-backup
  namespace: demo
spec:
  schedule: "13 10 * * *"
  suspend: {suspend}
  jobTemplate: {{}}
"""


@pytest.fixture
def git_repository(monkeypatch: pytest.MonkeyPatch) -> GitRepository:
    """Return a factory for temporary Git repositories, isolated from any outer Git state."""

    return isolated_git_repository(monkeypatch)


def _apply(
    tmp_path: Path,
    git_repository: GitRepository,
    *,
    repo: str,
    live: str | None,
    extra=(),
    lookup_fails=False,
    text=None,
    working=None,
    commit=True,
):
    """Run the script with a fake kubectl, and return its result and the applied manifest.

    The manifest is committed unless ``commit`` is false. Then the commit holds no file.
    ``working`` replaces the working file after the commit.
    """
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir(exist_ok=True)
    applied = tmp_path / "applied.yaml"
    applied.unlink(missing_ok=True)
    # The lookup prints name/suspend, or nothing for a CronJob that does not exist.
    lookup = "exit 1" if lookup_fails else f"printf '%s' '{live or ''}'"
    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        'case "$*" in\n'
        f"  *' get cronjob '*) {lookup} ;;\n"
        f"  *'apply -f -'*) cat > '{applied}' ;;\n"
        "  *) exit 9 ;;\n"
        "esac\n",
    )
    root = git_repository(
        tmp_path / "repo",
        {"cronjob.yaml": text if text is not None else MANIFEST.format(suspend=repo)},
    )
    manifest = root / "cronjob.yaml"
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid"]
    if not commit:
        subprocess.run(
            ["git", "-C", str(root), "rm", "-q", "--cached", "cronjob.yaml"], check=True
        )
    subprocess.run(
        ["git", "-C", str(root), *identity, "commit", "-q", "--allow-empty", "-m", "m"],
        check=True,
    )
    if working is not None:
        manifest.write_text(working)
    proc = subprocess.run(
        ["bash", str(SCRIPT), str(manifest), "demo", "demo-backup", *extra],
        env={**os.environ, "PATH": f"{fake_bin}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        check=False,
    )
    result = yaml.safe_load(applied.read_text()) if applied.exists() else None
    return proc, result


@pytest.mark.parametrize(
    ("repo", "live", "expected"),
    [
        ("true", "demo-backup/false", False),
        ("false", "demo-backup/true", True),
        ("false", "demo-backup/", False),
        ("false", None, True),
        ("true", None, True),
    ],
)
def test_apply_keeps_the_live_state_and_starts_a_new_cronjob_suspended(
    tmp_path, git_repository, repo, live, expected
):
    """A routine apply cannot stop a running schedule or start a held one."""
    proc, applied = _apply(tmp_path, git_repository, repo=repo, live=live)
    assert proc.returncode == 0, proc.stderr
    assert applied["spec"]["suspend"] is expected
    assert applied["spec"]["schedule"] == "13 10 * * *"


def test_enable_applies_the_cronjob_running(tmp_path, git_repository):
    """After its qualification passes, --enable starts the schedule."""
    proc, applied = _apply(
        tmp_path, git_repository, repo="false", live="demo-backup/true", extra=["--enable"]
    )
    assert proc.returncode == 0, proc.stderr
    assert applied["spec"]["suspend"] is False


def test_failed_lookup_applies_nothing(tmp_path, git_repository):
    """An unreadable live CronJob must not fall back to a suspended apply."""
    proc, applied = _apply(
        tmp_path, git_repository, repo="false", live=None, lookup_fails=True
    )
    assert proc.returncode != 0
    assert applied is None


def test_manifest_needs_exactly_one_suspend_line(tmp_path, git_repository):
    """Refuse a manifest whose one suspend value the script cannot set."""
    two = MANIFEST.format(suspend="false") + "---\n" + MANIFEST.format(suspend="true")
    proc, applied = _apply(
        tmp_path, git_repository, repo="", live="demo-backup/false", text=two
    )
    assert proc.returncode == 2
    assert "Expected one CronJob suspend line" in proc.stderr
    assert applied is None


def test_a_working_edit_stays_out_of_the_apply(tmp_path, git_repository):
    """The script applies the committed manifest, and names the working edit."""
    edit = MANIFEST.format(suspend="false").replace("13 10 * * *", "0 0 * * *")
    proc, applied = _apply(
        tmp_path, git_repository, repo="false", live="demo-backup/false", working=edit
    )
    assert proc.returncode == 0, proc.stderr
    assert applied["spec"]["schedule"] == "13 10 * * *"
    assert "Warning: the working file cronjob.yaml differs from " in proc.stderr


def test_an_uncommitted_manifest_applies_nothing(tmp_path, git_repository):
    """A manifest that HEAD does not hold stops the script with 2, before the suspend check."""
    proc, applied = _apply(
        tmp_path, git_repository, repo="false", live="demo-backup/false", commit=False
    )
    assert proc.returncode == 2
    assert "cronjob.yaml is not in " in proc.stderr
    assert "Expected one CronJob suspend line" not in proc.stderr
    assert applied is None
