"""Keep sensor artifact and approval digests exact while hashing through streams."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from common.io.file_hashes import sha256_file
from sensors.reconciliation import sensor_store_reconciliation_job as reconciliation
from sensors.influxdb import dragino_numeric_mutation as mutation


@pytest.mark.parametrize("content", [b"", bytes(range(256)), b"report\x00" * 400_000])
def test_streamed_hash_passes_both_sensor_guards(tmp_path, monkeypatch, content) -> None:
    """Approved bytes pass both guards without a whole-file read, including multiple chunks."""
    artifact = tmp_path / "artifact"
    artifact.write_bytes(content)
    expected = hashlib.sha256(content).hexdigest()
    report = tmp_path / "report.json"
    payload = {"apply": False, "artifact_sha256": expected}
    report.write_text(json.dumps(payload))
    monkeypatch.setenv("RECONCILIATION_APPROVED_REPORT_SHA256", expected)

    def reject_whole_read(self):
        pytest.fail("artifact hashing must not load the whole file")

    monkeypatch.setattr(Path, "read_bytes", reject_whole_read)
    assert sha256_file(artifact) == expected
    reconciliation._require_reviewed_apply(artifact, apply=True)
    assert (
        mutation._verified_report(
            SimpleNamespace(output=artifact, report=report), expected_applied=False
        )
        == payload
    )


def test_reviewed_report_rejects_changed_bytes(tmp_path, monkeypatch) -> None:
    """A digest from different bytes cannot authorize the mounted report."""
    report = tmp_path / "report"
    report.write_bytes(b"changed")
    monkeypatch.setenv(
        "RECONCILIATION_APPROVED_REPORT_SHA256", hashlib.sha256(b"approved").hexdigest()
    )
    with pytest.raises(ValueError, match="does not match the mounted parity report"):
        reconciliation._require_reviewed_apply(report, apply=True)


def test_dry_run_needs_neither_report_nor_approval(tmp_path, monkeypatch) -> None:
    """The dry-run guard exits before any file or approval-variable access."""
    monkeypatch.delenv("RECONCILIATION_APPROVED_REPORT_SHA256", raising=False)
    reconciliation._require_reviewed_apply(tmp_path / "absent", apply=False)


def test_missing_report_still_raises_file_error(tmp_path, monkeypatch) -> None:
    """An approved hash cannot hide a missing mounted report."""
    monkeypatch.setenv("RECONCILIATION_APPROVED_REPORT_SHA256", "digest")
    with pytest.raises(FileNotFoundError):
        reconciliation._require_reviewed_apply(tmp_path / "absent", apply=True)
