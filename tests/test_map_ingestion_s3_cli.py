"""Tests for the shared map-ingestion AWS CLI command owner."""

from __future__ import annotations

from dataclasses import fields
from importlib.util import find_spec
from pathlib import Path
import subprocess

import pytest

from map.ingestion import (
    dagster_artifact_io,
    dagster_artifact_s3,
    dagster_report_writers,
    embedded_gps_s3,
    extractor_s3_materialization,
    review_action_copy_execution,
    review_action_copy_report,
    review_action_copy_requests,
    review_action_execution_reports,
    review_action_requests,
    review_action_rollback_requests,
    review_action_s3_operations,
    review_action_s3_transport,
    s3_inventory,
    sorted_mismatch_corrections,
    sorted_mismatch_s3_transport,
)
from map.ingestion import s3_cli
from map.ingestion.s3_inventory import list_s3_objects


def test_aws_cli_command_construction_and_execution_have_one_owner() -> None:
    """Keep shared AWS CLI setup and text execution out of operation modules."""

    assert s3_cli.__all__ == ["AwsCliTextRunner", "aws_cli_base", "run_aws_cli"]
    for module in (
        s3_inventory,
        extractor_s3_materialization,
        embedded_gps_s3,
        dagster_artifact_io,
        dagster_artifact_s3,
        dagster_report_writers,
    ):
        assert "subprocess" not in module.__dict__


def test_review_actions_do_not_restore_cli_runtime_dispatch() -> None:
    """Keep guarded review actions on the image-guaranteed boto3 owner."""

    assert find_spec("map.ingestion.review_action_cli_s3") is None
    assert find_spec("map.ingestion.review_action_s3_execution") is None
    request_field_names = {
        field.name for field in fields(review_action_requests.ReviewActionWorkflowRequest)
    }
    assert request_field_names.isdisjoint({"aws_cli", "runner"})
    mismatch_request_field_names = {
        field.name
        for field in fields(sorted_mismatch_corrections.SortedMismatchCorrectionRequest)
    }
    assert "aws_cli" not in mismatch_request_field_names
    for module in (
        review_action_copy_execution,
        review_action_copy_report,
        review_action_copy_requests,
        review_action_execution_reports,
        review_action_rollback_requests,
        review_action_s3_operations,
        review_action_s3_transport,
        review_action_requests,
    ):
        assert "AwsCliTextRunner" not in module.__dict__
        assert "MAP_REVIEW_ACTION_S3_RUNTIME" not in module.__dict__


def test_run_aws_cli_captures_decoded_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shared command execution should keep callers' nonzero return-code policies intact."""

    seen: dict[str, object] = {}

    def fake_run(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
        text: bool,
    ) -> subprocess.CompletedProcess[str]:
        seen["command"] = command
        seen["check"] = check
        seen["capture_output"] = capture_output
        seen["text"] = text
        return subprocess.CompletedProcess(command, 3, "partial output", "failure detail")

    monkeypatch.setattr(s3_cli.subprocess, "run", fake_run)

    result = s3_cli.run_aws_cli(("aws", "s3", "ls"))

    assert result.returncode == 3
    assert result.stderr == "failure detail"
    assert seen == {
        "command": ["aws", "s3", "ls"],
        "check": False,
        "capture_output": True,
        "text": True,
    }


def test_list_s3_objects_uses_configured_aws_cli(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allow Dagster pods to use the PVC-backed virtualenv AWS CLI."""

    commands: list[list[str]] = []
    monkeypatch.setenv("MAP_AWS_CLI", "/dagster-home/venv/bin/aws")

    def fake_aws_cli_json(command: list[str]) -> dict[str, object]:
        commands.append(command)
        return {"Contents": [], "IsTruncated": False}

    monkeypatch.setattr(s3_inventory, "_aws_cli_json", fake_aws_cli_json)

    assert list_s3_objects("ihv-cenic", "IHV_UPLOAD/_unsorted") == []
    assert commands[0][:4] == [
        "/dagster-home/venv/bin/aws",
        "s3api",
        "list-objects-v2",
        "--bucket",
    ]


def test_list_s3_objects_uses_path_aws_without_an_explicit_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep obsolete environment and image-path discovery out of CLI resolution."""

    commands: list[list[str]] = []
    monkeypatch.delenv("MAP_AWS_CLI", raising=False)
    monkeypatch.setenv("DAGSTER_HOME", "/retired/dagster-home")
    monkeypatch.setenv("VIRTUAL_ENV", "/retired/virtualenv")

    def fake_aws_cli_json(command: list[str]) -> dict[str, object]:
        commands.append(command)
        return {"Contents": [], "IsTruncated": False}

    monkeypatch.setattr(s3_inventory, "_aws_cli_json", fake_aws_cli_json)

    assert list_s3_objects("ihv-cenic", "IHV_UPLOAD/_unsorted") == []
    assert commands[0][0] == "aws"
    source = Path(s3_cli.__file__).read_text(encoding="utf-8")
    assert "DAGSTER_HOME" not in source
    assert "VIRTUAL_ENV" not in source
    assert "/opt/map-dagster-venv/bin/aws" not in source


def test_sorted_mismatch_runtime_uses_the_shared_aws_cli_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep mismatch correction from restoring its own CLI environment lookup."""

    monkeypatch.setenv("MAP_AWS_CLI", "/configured/map-aws")

    runtime = sorted_mismatch_s3_transport.runtime_from_request(
        endpoint_url="https://s3.example.test",
    )

    assert runtime.aws == "/configured/map-aws"
    assert runtime.endpoint_url == "https://s3.example.test"
    source = Path(sorted_mismatch_s3_transport.__file__).read_text(encoding="utf-8")
    assert "MAP_AWS_CLI" not in source
    dagster_source = Path("map/ingestion/dagster_sorted_mismatch_corrections.py").read_text(
        encoding="utf-8"
    )
    assert "aws_cli" not in dagster_source
    assert "/opt/map-dagster-venv/bin/aws" not in dagster_source
