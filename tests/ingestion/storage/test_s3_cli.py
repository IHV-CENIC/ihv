"""Tests for shared AWS CLI transport and map-ingestion ownership boundaries."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import fields
from importlib.util import find_spec
from pathlib import Path
import subprocess

import pytest

from ingestion.dagster import dagster_report_writers
from ingestion.media.gps_evidence import embedded_s3 as embedded_gps_s3
from ingestion.media.extractor import s3_materialization as extractor_s3_materialization
from ingestion.review import review_action_copy_report
from ingestion.review import review_action_copy_requests
from ingestion.review import review_actions
from ingestion.review import review_action_requests
from ingestion.review import review_action_rollback_requests
from ingestion.review import review_action_s3_operations
from ingestion.review import review_action_s3_transport
from ingestion.storage import report_artifacts, s3_report_artifacts
from ingestion.storage import s3_text_objects
from ingestion.storage import s3_scanner
from ingestion.sorting.mismatch import corrections as sorted_mismatch_corrections
from ingestion.sorting.mismatch import s3_transport as sorted_mismatch_s3_transport
from tests.support.subprocess_test_support import RecordingTextCommandRunner
from common.s3 import cli as s3_cli
from ingestion.sorter import runtime_s3
from common.s3.cli import list_s3_objects


def _empty_listing_recorder(
    commands: list[list[str]],
) -> Callable[[list[str]], dict[str, object]]:
    """Return an empty-listing AWS fake that records commands in call order.

    Args:
        commands: Mutable command log owned by the calling test.

    Returns:
        AWS JSON callable that records each command and returns one complete empty page.
    """

    def record(command: list[str]) -> dict[str, object]:
        commands.append(command)
        return {"Contents": [], "IsTruncated": False}

    return record


def test_aws_cli_command_construction_and_execution_have_one_owner() -> None:
    """Keep shared AWS CLI setup and captured execution out of operation modules."""

    assert s3_cli.__all__ == [
        "AwsCliTextRunner",
        "aws_cli_base",
        "aws_cli_json",
        "list_s3_objects",
        "run_aws_cli",
        "run_aws_cli_bytes",
    ]
    for module in (
        s3_scanner,
        extractor_s3_materialization,
        embedded_gps_s3,
        report_artifacts,
        s3_report_artifacts,
        dagster_report_writers,
        runtime_s3,
        s3_text_objects,
        sorted_mismatch_s3_transport,
    ):
        assert "subprocess" not in module.__dict__

    assert find_spec("ingestion.s3_cli") is None
    assert find_spec("ingestion.s3_inventory") is None
    for retired_name in ("aws_cli_base_cmd", "aws_cli_json", "list_s3_objects"):
        assert retired_name not in runtime_s3.__dict__


def test_review_actions_do_not_restore_cli_runtime_dispatch() -> None:
    """Keep guarded review actions on the image-guaranteed boto3 owner."""

    assert find_spec("ingestion.review_action_cli_s3") is None
    assert find_spec("ingestion.review_action_s3_execution") is None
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
        review_action_copy_report,
        review_action_copy_requests,
        review_actions,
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


def test_run_aws_cli_bytes_captures_binary_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep S3 object bytes on the shared subprocess owner without implicit decoding."""

    seen: dict[str, object] = {}

    def fake_run(
        command: list[str],
        *,
        check: bool,
        capture_output: bool,
    ) -> subprocess.CompletedProcess[bytes]:
        seen.update(
            command=command,
            check=check,
            capture_output=capture_output,
        )
        return subprocess.CompletedProcess(command, 0, b"object bytes", b"")

    monkeypatch.setattr(s3_cli.subprocess, "run", fake_run)

    result = s3_cli.run_aws_cli_bytes(("aws", "s3", "cp", "s3://bucket/key", "-"))

    assert result.stdout == b"object bytes"
    assert seen == {
        "command": ["aws", "s3", "cp", "s3://bucket/key", "-"],
        "check": False,
        "capture_output": True,
    }


@pytest.mark.parametrize(
    ("result", "message"),
    (
        (subprocess.CompletedProcess(["aws"], 2, "", "access denied"), "access denied"),
        (
            subprocess.CompletedProcess(["aws"], 0, "not-json", ""),
            "Failed to decode AWS CLI JSON output",
        ),
        (
            subprocess.CompletedProcess(["aws"], 0, "[]", ""),
            "AWS CLI JSON output was not an object",
        ),
    ),
)
def test_aws_cli_json_rejects_failed_or_invalid_responses(
    monkeypatch: pytest.MonkeyPatch,
    result: subprocess.CompletedProcess[str],
    message: str,
) -> None:
    """Fail closed before paginated consumers inspect unusable AWS responses."""
    monkeypatch.setattr(s3_cli, "run_aws_cli", lambda _command: result)

    with pytest.raises(RuntimeError, match=message):
        s3_cli.aws_cli_json(["aws", "s3api", "list-objects-v2"])


def test_list_s3_objects_uses_configured_aws_cli(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allow Dagster pods to use the PVC-backed virtualenv AWS CLI."""

    commands: list[list[str]] = []
    monkeypatch.setenv("MAP_AWS_CLI", "/dagster-home/venv/bin/aws")
    monkeypatch.setattr(s3_cli, "aws_cli_json", _empty_listing_recorder(commands))

    assert list_s3_objects("ihv-cenic", "IHV_UPLOAD/_unsorted") == []
    assert commands[0][:4] == [
        "/dagster-home/venv/bin/aws",
        "s3api",
        "list-objects-v2",
        "--bucket",
    ]


def test_aws_cli_base_accepts_explicit_executable_and_profile() -> None:
    """Let non-map consumers share transport without map-only environment mutation."""

    assert s3_cli.aws_cli_base(
        "https://s3.example.test",
        executable="/opt/ihv/bin/aws",
        profile="field-backup",
    ) == [
        "/opt/ihv/bin/aws",
        "--profile",
        "field-backup",
        "--endpoint-url",
        "https://s3.example.test",
    ]


def test_list_s3_objects_forwards_consumer_global_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Preserve operation-specific timeout policy without duplicating pagination."""

    commands: list[list[str]] = []
    monkeypatch.setattr(s3_cli, "aws_cli_json", _empty_listing_recorder(commands))

    assert (
        list_s3_objects(
            "ihv-cenic",
            "IHV/SORTED/BLOCKS/",
            executable="/opt/ihv/bin/aws",
            global_options=(
                "--cli-connect-timeout",
                "60",
                "--cli-read-timeout",
                "300",
            ),
        )
        == []
    )
    assert commands == [
        [
            "/opt/ihv/bin/aws",
            "--cli-connect-timeout",
            "60",
            "--cli-read-timeout",
            "300",
            "s3api",
            "list-objects-v2",
            "--bucket",
            "ihv-cenic",
            "--prefix",
            "IHV/SORTED/BLOCKS/",
        ]
    ]


def test_list_s3_objects_uses_path_aws_without_an_explicit_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep obsolete environment and image-path discovery out of CLI resolution."""

    commands: list[list[str]] = []
    monkeypatch.delenv("MAP_AWS_CLI", raising=False)
    monkeypatch.setenv("DAGSTER_HOME", "/retired/dagster-home")
    monkeypatch.setenv("VIRTUAL_ENV", "/retired/virtualenv")
    monkeypatch.setattr(s3_cli, "aws_cli_json", _empty_listing_recorder(commands))

    assert list_s3_objects("ihv-cenic", "IHV_UPLOAD/_unsorted") == []
    assert commands[0][0] == "aws"
    source = Path(s3_cli.__file__).read_text(encoding="utf-8")
    assert "DAGSTER_HOME" not in source
    assert "VIRTUAL_ENV" not in source
    assert "/opt/map-dagster-venv/bin/aws" not in source


def test_list_s3_objects_returns_raw_dictionaries_across_every_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep pagination shared while leaving placeholder filtering to consumers."""
    monkeypatch.delenv("MAP_AWS_CLI", raising=False)
    commands: list[list[str]] = []
    responses = iter(
        [
            {
                "Contents": [
                    {"Key": "IHV_UPLOAD/_unsorted/set/a.jpg"},
                    {"Key": "IHV_UPLOAD/_unsorted/set/._a.jpg"},
                    "malformed",
                ],
                "IsTruncated": True,
                "NextContinuationToken": "next-page",
            },
            {
                "Contents": [{"Key": "IHV_UPLOAD/_unsorted/set/b.jpg"}],
                "IsTruncated": False,
            },
        ]
    )

    def fake_aws_cli_json(command: list[str]) -> dict[str, object]:
        commands.append(command)
        return next(responses)

    monkeypatch.setattr(s3_cli, "aws_cli_json", fake_aws_cli_json)

    objects = list_s3_objects(
        "ihv-cenic",
        "IHV_UPLOAD/_unsorted",
        "https://s3.example.test",
    )

    assert [item["Key"] for item in objects] == [
        "IHV_UPLOAD/_unsorted/set/a.jpg",
        "IHV_UPLOAD/_unsorted/set/._a.jpg",
        "IHV_UPLOAD/_unsorted/set/b.jpg",
    ]
    assert commands[0] == [
        "aws",
        "--endpoint-url",
        "https://s3.example.test",
        "s3api",
        "list-objects-v2",
        "--bucket",
        "ihv-cenic",
        "--prefix",
        "IHV_UPLOAD/_unsorted",
    ]
    assert commands[1][-2:] == ["--continuation-token", "next-page"]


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
    dagster_source = Path(
        "ingestion/dagster/dagster_sorted_mismatch_corrections.py"
    ).read_text(encoding="utf-8")
    assert "aws_cli" not in dagster_source
    assert "/opt/map-dagster-venv/bin/aws" not in dagster_source


def test_sorted_mismatch_operations_use_shared_execution_and_json_decoding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep correction timeouts and errors local while sharing the generic CLI mechanics."""

    runtime = sorted_mismatch_s3_transport.SortedMismatchRuntime(
        aws="/opt/ihv/bin/aws",
        endpoint_url="https://s3.example.test",
    )
    json_commands: list[list[str]] = []
    text_runner = RecordingTextCommandRunner()

    def run_json(command: list[str]) -> dict[str, object]:
        json_commands.append(command)
        return {"ContentLength": 42}

    monkeypatch.setattr(s3_cli, "run_aws_cli", text_runner)
    monkeypatch.setattr(s3_cli, "aws_cli_json", run_json)

    sorted_mismatch_s3_transport.sync_prefix(
        "s3://ihv-cenic/source/",
        "s3://ihv-cenic/destination/",
        runtime,
    )
    assert sorted_mismatch_s3_transport.head_object(
        "IHV/SORTED/BLOCKS/H4/image.jpg",
        sorted_mismatch_s3_transport.SortedMismatchS3Root(
            bucket="ihv-cenic",
            prefix="IHV/SORTED/BLOCKS",
        ),
        runtime,
    ) == {"ContentLength": 42}

    expected_base = [
        "/opt/ihv/bin/aws",
        "--endpoint-url",
        "https://s3.example.test",
        "--cli-connect-timeout",
        "60",
        "--cli-read-timeout",
        "300",
    ]
    assert [call.args for call in text_runner.calls] == [
        [
            *expected_base,
            "s3",
            "sync",
            "s3://ihv-cenic/source/",
            "s3://ihv-cenic/destination/",
            "--only-show-errors",
        ]
    ]
    assert json_commands == [
        [
            *expected_base,
            "s3api",
            "head-object",
            "--bucket",
            "ihv-cenic",
            "--key",
            "IHV/SORTED/BLOCKS/H4/image.jpg",
        ]
    ]
    assert "run_aws" not in sorted_mismatch_s3_transport.__dict__
    assert "run_aws_json" not in sorted_mismatch_s3_transport.__dict__

    def reject_json(_command: list[str]) -> dict[str, object]:
        raise RuntimeError("access denied")

    monkeypatch.setattr(s3_cli, "aws_cli_json", reject_json)
    with pytest.raises(RuntimeError, match="aws s3api head-object failed: access denied"):
        sorted_mismatch_s3_transport.head_object(
            "IHV/SORTED/BLOCKS/H4/image.jpg",
            sorted_mismatch_s3_transport.SortedMismatchS3Root(
                bucket="ihv-cenic",
                prefix="IHV/SORTED/BLOCKS",
            ),
            runtime,
        )
