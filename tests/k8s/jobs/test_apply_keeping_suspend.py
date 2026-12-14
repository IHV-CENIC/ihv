"""Apply a CronJob manifest without changing the suspended state of the live CronJob."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess

import pytest
import yaml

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


def _apply(
    tmp_path: Path, *, repo: str, live: str | None, extra=(), lookup_fails=False, text=None
):
    """Run the script with a fake kubectl, and return its result and the applied manifest."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir(exist_ok=True)
    applied = tmp_path / "applied.yaml"
    applied.unlink(missing_ok=True)
    # The lookup prints name/suspend, or nothing for a CronJob that does not exist.
    lookup = "exit 1" if lookup_fails else f"printf '%s' '{live or ''}'"
    (fake_bin / "kubectl").write_text(
        "#!/bin/bash\n"
        'case "$*" in\n'
        f"  *' get cronjob '*) {lookup} ;;\n"
        f"  *'apply -f -'*) cat > '{applied}' ;;\n"
        "  *) exit 9 ;;\n"
        "esac\n"
    )
    (fake_bin / "kubectl").chmod(0o755)
    manifest = tmp_path / "cronjob.yaml"
    manifest.write_text(text if text is not None else MANIFEST.format(suspend=repo))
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
    tmp_path, repo, live, expected
):
    """A routine apply cannot stop a running schedule or start a held one."""
    proc, applied = _apply(tmp_path, repo=repo, live=live)
    assert proc.returncode == 0, proc.stderr
    assert applied["spec"]["suspend"] is expected
    assert applied["spec"]["schedule"] == "13 10 * * *"


def test_enable_applies_the_cronjob_running(tmp_path):
    """After its qualification passes, --enable starts the schedule."""
    proc, applied = _apply(tmp_path, repo="false", live="demo-backup/true", extra=["--enable"])
    assert proc.returncode == 0, proc.stderr
    assert applied["spec"]["suspend"] is False


def test_failed_lookup_applies_nothing(tmp_path):
    """An unreadable live CronJob must not fall back to a suspended apply."""
    proc, applied = _apply(tmp_path, repo="false", live=None, lookup_fails=True)
    assert proc.returncode != 0
    assert applied is None


def test_manifest_needs_exactly_one_suspend_line(tmp_path):
    """Refuse a manifest whose one suspend value the script cannot set."""
    two = MANIFEST.format(suspend="false") + "---\n" + MANIFEST.format(suspend="true")
    proc, applied = _apply(tmp_path, repo="", live="demo-backup/false", text=two)
    assert proc.returncode == 2
    assert "Expected one CronJob suspend line" in proc.stderr
    assert applied is None
