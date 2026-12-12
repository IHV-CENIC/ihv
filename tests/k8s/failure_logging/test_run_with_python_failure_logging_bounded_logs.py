"""Keep Python-wrapper failure-log captures bounded and private, live output unchanged."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest

from tests.support.failure_log_s3_test_support import recording_s3_puts


def test_bounded_logs_keep_tail_and_redact_secrets_without_changing_live_output(tmp_path):
    """Retain bounded diagnostics across long lines, chunk edges and private arguments."""
    secret = "fixture-private-value-0123456789"
    output = "x" * 8187 + secret + "y" * 24000 + secret + " END\n"
    with recording_s3_puts() as (endpoint, uploads):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "k8s.failure_logging.run_with_python_failure_logging",
                "--",
                sys.executable,
                "-c",
                "import os,sys; value=os.environ['FIXTURE_OUTPUT']; "
                "sys.stdout.write(value); sys.stderr.write(value); raise SystemExit(19)",
                secret,
            ],
            env={
                **os.environ,
                "PYTHONPATH": str(Path(__file__).resolve().parents[3]),
                "TMPDIR": str(tmp_path),
                "PERSIST_COMMAND_LOGS_ONLY": "1",
                "PERSIST_LOG_MAX_BYTES": "128",
                "PERSIST_LOG_REDACT_ENV": "FIXTURE_SECRET",
                "FIXTURE_SECRET": secret,
                "FIXTURE_OUTPUT": output,
                "SEND_FAILURE_ALERTS": "0",
                "LOG_S3_ENDPOINT_URL": endpoint,
                "AWS_ACCESS_KEY_ID": "fixture-access",
                "AWS_SECRET_ACCESS_KEY": "fixture-secret",
                "POD_NAME": "bounded-fixture",
                "POD_NAMESPACE": "fixture-ns",
            },
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    assert result.returncode == 19, result.stderr
    assert result.stdout == output and output in result.stderr
    artifacts = {Path(key).name: value for key, value in uploads.items()}
    assert set(artifacts) == {
        "stdout.log",
        "stderr.log",
        "metadata.env",
        "wrapped-command.env",
    }
    for name in ["stdout.log", "stderr.log"]:
        assert 0 < len(artifacts[name]) <= 128
        assert artifacts[name].decode().endswith("[REDACTED] END\n")
    assert secret.encode() not in b"".join(artifacts.values())
    assert b"log_max_bytes=128" in artifacts["wrapped-command.env"]
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("limit", ["-1", "invalid"])
def test_invalid_log_limit_fails_before_running_a_child(tmp_path, limit):
    """Reject an invalid capture policy before a command can have side effects."""
    marker = tmp_path / "child-ran"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "k8s.failure_logging.run_with_python_failure_logging",
            "--",
            sys.executable,
            "-c",
            "from pathlib import Path; Path(__import__('sys').argv[1]).touch()",
            str(marker),
        ],
        env={**os.environ, "PERSIST_LOG_MAX_BYTES": limit},
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 2 and "PERSIST_LOG_MAX_BYTES" in result.stderr
    assert not marker.exists()
