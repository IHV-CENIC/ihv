"""Regression tests for the shared Kubernetes failure alert helper."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_alert_helper_skips_when_smtp_env_is_missing() -> None:
    """Missing SMTP configuration should not mask the wrapped job failure path."""

    helper = REPO_ROOT / "scripts" / "send_k8s_failure_alert.py"
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("SMTP_") and key not in {"ALERT_EMAIL_TO"}
    }

    proc = subprocess.run(
        [
            sys.executable,
            str(helper),
            "job",
            "demo-job",
            "demo-ns",
            "--reason",
            "demo failed",
            "--exit-code",
            "7",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0
    assert "SMTP alerting skipped; missing env:" in proc.stderr
