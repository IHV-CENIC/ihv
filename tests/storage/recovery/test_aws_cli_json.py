"""Preserve AWS CLI retries for recovery reads and one attempt for the restore callers."""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any, Callable

import pytest

from storage.recovery import audit_studio_s3_deletions as audit
from storage.recovery import aws_cli_json
from storage.recovery import restore_s3_recovery_to_local as local_restore
from storage.recovery import restore_studio_s3_deletions as restore
from storage.recovery import verify_studio_s3_restoration as verifier


@pytest.fixture(params=["audit", "verifier"])
def invocation(
    request: pytest.FixtureRequest,
) -> tuple[Callable[[], Any], list[str], str, str]:
    """Bind each real caller with its existing command and error policy."""
    if request.param == "audit":
        command = ["aws", "s3api", "list-object-versions"]
        return (
            lambda: audit.run_aws_json(command),
            command,
            "AWS CLI response was not an object",
            "unknown AWS CLI failure",
        )
    return (
        lambda: verifier.head_object(["aws", "--endpoint-url", "endpoint"], "bucket", "key"),
        [
            "aws",
            "--endpoint-url",
            "endpoint",
            "s3api",
            "head-object",
            "--bucket",
            "bucket",
            "--key",
            "key",
        ],
        "Unexpected head-object response for key",
        "unknown error",
    )


def test_success_on_fifth_attempt_keeps_command_and_backoff(monkeypatch, invocation) -> None:
    """Retry command failures four times and return the fifth response unchanged."""
    invoke, expected_command, _, _ = invocation
    calls = []
    waits = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        if len(calls) < 5:
            return subprocess.CompletedProcess(command, 1, "", "temporary failure")
        return subprocess.CompletedProcess(command, 0, '{"ETag":"quoted"}', "")

    monkeypatch.setattr(aws_cli_json.subprocess, "run", run)
    monkeypatch.setattr(aws_cli_json.time, "sleep", waits.append)
    assert invoke() == {"ETag": "quoted"}
    assert (
        calls
        == [(expected_command, {"check": False, "capture_output": True, "text": True})] * 5
    )
    assert waits == [2, 4, 8, 16]


@pytest.mark.parametrize(
    "stdout,stderr,expected", [(" out ", " err ", "err"), (" out ", "", "out"), ("", "", None)]
)
def test_final_failure_retains_diagnostic_priority(
    monkeypatch, invocation, stdout, stderr, expected
) -> None:
    """Five failed commands select stderr, stdout, then the caller's fallback."""
    invoke, _, _, fallback = invocation
    calls = []
    waits = []

    def run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 2, stdout, stderr)

    monkeypatch.setattr(aws_cli_json.subprocess, "run", run)
    monkeypatch.setattr(aws_cli_json.time, "sleep", waits.append)
    with pytest.raises(RuntimeError) as error:
        invoke()
    assert str(error.value) == (fallback if expected is None else expected)
    assert len(calls) == 5
    assert waits == [2, 4, 8, 16]


@pytest.mark.parametrize("response", ["", "[]", "broken", OSError("cannot launch")])
def test_empty_response_and_unretried_errors(monkeypatch, invocation, response) -> None:
    """An empty success is an object; launch and parse failures stop immediately."""
    invoke, _, response_error, _ = invocation
    calls = []
    waits = []

    def run(command, **kwargs):
        calls.append(command)
        if isinstance(response, OSError):
            raise response
        return subprocess.CompletedProcess(command, 0, response, "")

    monkeypatch.setattr(aws_cli_json.subprocess, "run", run)
    monkeypatch.setattr(aws_cli_json.time, "sleep", waits.append)
    if response == "":
        assert invoke() == {}
    elif response == "[]":
        with pytest.raises(RuntimeError) as error:
            invoke()
        assert str(error.value) == response_error
    elif isinstance(response, OSError):
        with pytest.raises(OSError, match="cannot launch"):
            invoke()
    else:
        with pytest.raises(json.JSONDecodeError):
            invoke()
    assert len(calls) == 1
    assert waits == []


def test_restore_copy_runs_once_and_records_its_failure(monkeypatch, tmp_path) -> None:
    """A failed copy-object write does not run again, so it cannot add a second version."""
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "bucket": "bucket",
                "endpoint_url": "endpoint",
                "recovery_candidates": [
                    {
                        "key": "key",
                        "prior_version": {"version_id": "v1", "size": 3, "etag": "abc"},
                    }
                ],
            }
        )
    )
    report = tmp_path / "report.json"
    copies = []
    waits = []

    def run(command, **kwargs):
        if "copy-object" in command:
            copies.append(command)
            return subprocess.CompletedProcess(command, 1, "", "throttled")
        if "--version-id=v1" in command:
            return subprocess.CompletedProcess(
                command, 0, '{"ContentLength":3,"ETag":"abc"}', ""
            )
        return subprocess.CompletedProcess(command, 254, "", "Not Found")

    monkeypatch.setattr(aws_cli_json.subprocess, "run", run)
    monkeypatch.setattr(aws_cli_json.time, "sleep", waits.append)
    monkeypatch.setattr(
        sys,
        "argv",
        ["restore", "--manifest", str(manifest), "--report", str(report), "--apply"],
    )
    assert restore.main() == 1
    (result,) = json.loads(report.read_text())["results"]
    assert (result["status"], result["error"]) == ("failed", "throttled")
    assert len(copies) == 1
    assert waits == []


def test_local_restore_manifest_head_runs_once(monkeypatch) -> None:
    """A failed manifest read stops at once with the command diagnostic."""
    calls = []
    waits = []

    def run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 2, "", "denied")

    monkeypatch.setattr(aws_cli_json.subprocess, "run", run)
    monkeypatch.setattr(aws_cli_json.time, "sleep", waits.append)
    with pytest.raises(RuntimeError, match="^denied$"):
        local_restore.multipart_md5(
            aws="aws", endpoint_url="endpoint", bucket="bucket", key="key", expected_size=1
        )
    assert len(calls) == 1
    assert waits == []


def test_zero_attempts_is_rejected_before_any_command(monkeypatch) -> None:
    """A caller cannot ask for no command run and get an unexplained result."""
    monkeypatch.setattr(aws_cli_json.subprocess, "run", pytest.fail)
    with pytest.raises(ValueError, match="at least 1"):
        aws_cli_json.run_aws_json(["aws"], attempts=0)
