"""Regression coverage for local and S3 report artifact persistence."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

from ingestion.storage import report_artifacts
from ingestion.storage import s3_report_artifacts
from common.s3 import cli as s3_cli


def test_join_artifact_uri_handles_local_and_s3_roots(tmp_path: Path) -> None:
    """Artifact path joins should preserve local paths and S3 URI roots."""

    assert report_artifacts.join_artifact_uri(tmp_path, "run", "part.json") == (
        tmp_path / "run" / "part.json"
    )
    assert (
        report_artifacts.join_artifact_uri(
            "s3://ihv-cenic/root/",
            "/run/",
            "part.json",
        )
        == "s3://ihv-cenic/root/run/part.json"
    )


def test_write_and_read_json_report_handles_local_paths(tmp_path: Path) -> None:
    """Local artifact writes should keep the existing stable JSON format."""

    path = tmp_path / "nested" / "report.json"

    report_artifacts.write_json_report(path, {"ok": True})

    assert report_artifacts.read_json_report(path) == {"ok": True}


def test_optional_json_report_helpers_keep_cache_io_best_effort(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Optional cache helpers should ignore missing, malformed, and unavailable entries."""

    path = tmp_path / "cache.json"

    assert report_artifacts.read_optional_json_report(None) is None
    assert report_artifacts.read_optional_json_report(path) is None

    report_artifacts.write_optional_json_report(path, {"cached": True})

    assert report_artifacts.read_optional_json_report(path) == {"cached": True}

    path.write_text("{not json", encoding="utf-8")

    assert report_artifacts.read_optional_json_report(path) is None

    def unavailable(*_args, **_kwargs) -> None:
        raise RuntimeError("cache backend unavailable")

    monkeypatch.setattr(report_artifacts, "read_json_report", unavailable)

    assert report_artifacts.read_optional_json_report(path) is None

    monkeypatch.setattr(report_artifacts, "write_json_report", unavailable)

    report_artifacts.write_optional_json_report(path, {"cached": False})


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
        s3_report_artifacts,
        "_run_aws",
        lambda command, **_kwargs: calls.append(command),
    )

    published = s3_report_artifacts.publish_local_artifacts_to_s3(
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

    monkeypatch.setattr(s3_report_artifacts, "_run_aws", fake_run_aws)

    report_artifacts.write_json_report("s3://ihv-cenic/root/report.json", {"ok": True})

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

    monkeypatch.setattr(s3_report_artifacts, "_run_aws", fake_run_aws)

    reports = report_artifacts.read_json_reports(
        [
            "s3://ihv-cenic/root/run/b.json",
            "s3://ihv-cenic/root/run/a.json",
        ]
    )

    assert reports == [{"id": "b"}, {"id": "a"}]
    assert len(calls) == 1
    filters = calls[0][calls[0].index("cp") + 4 :]
    # Later filters win, so exclude everything first and include only the requested names.
    assert filters[:2] == ["--exclude", "*"]
    includes = [filters[i + 1] for i, arg in enumerate(filters) if arg == "--include"]
    assert sorted(includes) == ["a.json", "b.json"]


def test_read_json_reports_reads_one_s3_report_without_copying_its_prefix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One report must not pull the other objects that share its parent prefix."""

    calls: list[list[str]] = []

    def fake_run_aws(command: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, json.dumps({"id": "only"}), "")

    monkeypatch.setattr(s3_report_artifacts, "_run_aws", fake_run_aws)

    reports = report_artifacts.read_json_reports(["s3://ihv-cenic/root/reports/only.json"])

    assert reports == [{"id": "only"}]
    assert len(calls) == 1
    assert "--recursive" not in calls[0]
    assert calls[0][-2:] == ["s3://ihv-cenic/root/reports/only.json", "-"]


def test_read_json_reports_rejects_s3_bucket_without_an_object_key() -> None:
    """Artifact batching should retain its report-object requirement after parser sharing."""

    with pytest.raises(ValueError, match="must include bucket and key"):
        s3_report_artifacts.read_json_reports(["s3://ihv-cenic"])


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
    monkeypatch.setattr(
        s3_report_artifacts.time, "sleep", lambda seconds: sleeps.append(seconds)
    )

    result = s3_report_artifacts._run_aws(["aws", "s3", "cp", "source", "dest"])

    assert result.returncode == 0
    assert calls == [
        ["aws", "s3", "cp", "source", "dest"],
        ["aws", "s3", "cp", "source", "dest"],
    ]
    assert sleeps == [s3_report_artifacts.AWS_CLI_RETRY_DELAY_SECONDS]
