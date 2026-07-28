"""Tests for Dagster report artifact helpers."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

from map.ingestion import dagster_artifact_io as artifact_io
from map.ingestion import dagster_report_writers as writers
from map.ingestion import s3_cli


def test_join_artifact_uri_handles_local_and_s3_roots(tmp_path: Path) -> None:
    """Artifact path joins should preserve local paths and S3 URI roots."""

    assert artifact_io.join_artifact_uri(tmp_path, "run", "part.json") == (
        tmp_path / "run" / "part.json"
    )
    assert (
        artifact_io.join_artifact_uri(
            "s3://ihv-cenic/root/",
            "/run/",
            "part.json",
        )
        == "s3://ihv-cenic/root/run/part.json"
    )


def test_partial_report_artifact_path_uses_shared_mapping_key(tmp_path: Path) -> None:
    """Per-set fan-out partials should use one shared key/path convention."""

    relative_set_path = "M3M/DCIM/DJI_202606171318/003"

    mapping_key = writers.set_mapping_key(relative_set_path)

    assert mapping_key.startswith("set_M3M_DCIM_DJI_202606171318_003_")
    assert len(mapping_key.rsplit("_", 1)[-1]) == 10
    assert (
        writers.partial_report_artifact_path(
            tmp_path,
            "run-123",
            relative_set_path,
        )
        == tmp_path / "run-123" / f"{mapping_key}.json"
    )
    assert (
        writers.partial_report_artifact_path(
            "s3://ihv-cenic/root/parts",
            "run-123",
            relative_set_path,
        )
        == f"s3://ihv-cenic/root/parts/run-123/{mapping_key}.json"
    )


def test_write_and_read_json_report_handles_local_paths(tmp_path: Path) -> None:
    """Local artifact writes should keep the existing stable JSON format."""

    path = tmp_path / "nested" / "report.json"

    artifact_io.write_json_report(path, {"ok": True})

    assert artifact_io.read_json_report(path) == {"ok": True}


def test_optional_json_report_helpers_keep_cache_io_best_effort(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Optional cache helpers should ignore missing, malformed, and unavailable entries."""

    path = tmp_path / "cache.json"

    assert artifact_io.read_optional_json_report(None) is None
    assert artifact_io.read_optional_json_report(path) is None

    artifact_io.write_optional_json_report(path, {"cached": True})

    assert artifact_io.read_optional_json_report(path) == {"cached": True}

    path.write_text("{not json", encoding="utf-8")

    assert artifact_io.read_optional_json_report(path) is None

    def unavailable(*_args, **_kwargs) -> None:
        raise RuntimeError("cache backend unavailable")

    monkeypatch.setattr(artifact_io, "read_json_report", unavailable)

    assert artifact_io.read_optional_json_report(path) is None

    monkeypatch.setattr(artifact_io, "write_json_report", unavailable)

    artifact_io.write_optional_json_report(path, {"cached": False})


def test_write_json_report_uses_aws_cli_for_s3(
    monkeypatch,
) -> None:
    """S3 artifact writes should upload one stable JSON payload through AWS CLI."""

    calls: list[list[str]] = []

    def fake_run_aws(
        command: list[str],
    ) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        payload_path = Path(command[-2])
        assert json.loads(payload_path.read_text(encoding="utf-8")) == {"ok": True}
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(artifact_io, "_run_aws", fake_run_aws)

    artifact_io.write_json_report("s3://ihv-cenic/root/report.json", {"ok": True})

    assert calls
    assert calls[0][-1] == "s3://ihv-cenic/root/report.json"


def test_read_json_reports_batches_same_s3_parent(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """Same-prefix S3 partials should download once and preserve requested order."""

    downloaded_payloads: dict[str, dict[str, Any]] = {
        "a.json": {"id": "a"},
        "b.json": {"id": "b"},
    }
    calls: list[list[str]] = []

    def fake_run_aws(
        command: list[str],
    ) -> subprocess.CompletedProcess[str]:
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

    monkeypatch.setattr(artifact_io, "_run_aws", fake_run_aws)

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
        artifact_io.read_json_reports(["s3://ihv-cenic"])


def test_run_aws_retries_transient_cli_failure(monkeypatch) -> None:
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
    monkeypatch.setattr(artifact_io.time, "sleep", lambda seconds: sleeps.append(seconds))

    result = artifact_io._run_aws(["aws", "s3", "cp", "source", "dest"])

    assert result.returncode == 0
    assert calls == [
        ["aws", "s3", "cp", "source", "dest"],
        ["aws", "s3", "cp", "source", "dest"],
    ]
    assert sleeps == [artifact_io.AWS_CLI_RETRY_DELAY_SECONDS]
