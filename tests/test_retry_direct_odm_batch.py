"""Local-operator coverage for the direct-ODM retry Batch API adapter."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


import pytest

import ingestion.retry_direct_odm_batch as retry_direct_odm_batch


def test_cli_preflight_and_retry_share_a_required_token() -> None:
    """Require an explicit token in both preflight and processor command modes."""
    common = [
        "--manifest",
        "/tmp/approval.json",
        "--report-root",
        "/tmp/reports",
        "--dataset-id",
        "legacy-rgb",
        "--reason",
        "check orientation",
    ]
    with pytest.raises(SystemExit):
        retry_direct_odm_batch.parse_args(common)
    assert retry_direct_odm_batch.parse_args(
        [*common, "--preflight-only", "--retry-token", "x"]
    ).preflight_only
    assert not retry_direct_odm_batch.parse_args(
        [*common, "--retry-token", "x"]
    ).preflight_only


@pytest.mark.parametrize(
    "module", ["ingestion.retry_direct_odm_batch", "ingestion.diagnose_direct_odm_batch"]
)
def test_operator_help_loads_the_shared_batch_adapter(module):
    """Load both operator commands through the shared Batch adapter."""
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", module, "--help"],
        cwd=root,
        env={**os.environ, "PYTHONPATH": f"{root}:{root / 'mcp/src'}"},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "--dataset-id" in result.stdout
    assert "--retry-token" in result.stdout
