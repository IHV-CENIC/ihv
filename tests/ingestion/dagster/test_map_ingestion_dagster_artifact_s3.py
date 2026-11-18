"""Regression coverage for direct Dagster S3 artifact transport."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

from ingestion.dagster import dagster_artifact_s3 as artifact_s3
from ingestion.dagster import dagster_artifact_io as artifact_io
from storage.s3 import s3_cli


def test_publish_local_artifacts_to_s3_copies_finished_reports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Final local reports should be uploaded to the configured S3 reports root."""

    report = tmp_path / "unsorted-media-review-table.csv"
    report.write_text("set_id\nexample\n", encoding="utf-8")
    calls: list[list[str]] = []

    monkeypatch.setenv("MAP_AWS_CLI", "aws")
    monkeypatch.setattr(
        artifact_s3,
        "_run_aws",
        lambda command, **_kwargs: calls.append(command),
    )

    published = artifact_s3.publish_local_artifacts_to_s3(
        {"review_csv": report},
        "s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports",
    )

    assert published == {
        "review_csv": (
            "s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/"
            "unsorted-media-review-table.csv"
        )
    }
    assert calls == [
        [
            "aws",
            "s3",
            "cp",
            str(report),
            published["review_csv"],
            "--only-show-errors",
        ]
    ]


def test_write_json_report_uses_aws_cli_for_s3(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """S3 artifact writes should upload one stable JSON payload through AWS CLI."""

    calls: list[list[str]] = []

    def fake_run_aws(command: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        payload_path = Path(command[-2])
        assert json.loads(payload_path.read_text(encoding="utf-8")) == {"ok": True}
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(artifact_s3, "_run_aws", fake_run_aws)

    artifact_io.write_json_report("s3://ihv-cenic/root/report.json", {"ok": True})

    assert calls
    assert calls[0][-1] == "s3://ihv-cenic/root/report.json"


def test_read_json_reports_batches_same_s3_parent(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Same-prefix S3 partials should download once and preserve requested order."""

    downloaded_payloads: dict[str, dict[str, Any]] = {
        "a.json": {"id": "a"},
        "b.json": {"id": "b"},
    }
    calls: list[list[str]] = []

    def fake_run_aws(command: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        cp_index = command.index("cp")
        assert command[cp_index + 1] == "--recursive"
        assert command[cp_index + 2] == "s3://ihv-cenic/root/run/"
        destination = Path(command[cp_index + 3])
        assert destination != tmp_path
        for filename, payload in downloaded_payloads.items():
            (destination / filename).write_text(
                json.dumps(payload, sort_keys=True),
                encoding="utf-8",
            )
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(artifact_s3, "_run_aws", fake_run_aws)

    reports = artifact_io.read_json_reports(
        [
            "s3://ihv-cenic/root/run/b.json",
            "s3://ihv-cenic/root/run/a.json",
        ]
    )

    assert reports == [{"id": "b"}, {"id": "a"}]
    assert len(calls) == 1


def test_read_json_reports_rejects_s3_bucket_without_an_object_key() -> None:
    """Artifact batching should retain its report-object requirement after parser sharing."""

    with pytest.raises(ValueError, match="must include bucket and key"):
        artifact_s3.read_json_reports(["s3://ihv-cenic"])


def test_run_aws_retries_transient_cli_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Transient artifact-copy failures should retry before failing a Dagster step."""

    calls: list[list[str]] = []
    sleeps: list[float] = []

    def fake_run(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
        text: bool,
    ) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        assert check is False
        assert capture_output is True
        assert text is True
        if len(calls) == 1:
            return subprocess.CompletedProcess(command, 1, "", "temporary s3 failure")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(s3_cli.subprocess, "run", fake_run)
    monkeypatch.setattr(artifact_s3.time, "sleep", lambda seconds: sleeps.append(seconds))

    result = artifact_s3._run_aws(["aws", "s3", "cp", "source", "dest"])

    assert result.returncode == 0
    assert calls == [
        ["aws", "s3", "cp", "source", "dest"],
        ["aws", "s3", "cp", "source", "dest"],
    ]
    assert sleeps == [artifact_s3.AWS_CLI_RETRY_DELAY_SECONDS]
