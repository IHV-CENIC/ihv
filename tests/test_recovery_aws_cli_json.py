"""Preserve AWS CLI retries and diagnostics through both recovery read callers."""

from __future__ import annotations

import json
import subprocess
from typing import Any, Callable

import pytest

from storage.recovery import audit_studio_s3_deletions as audit
from storage.recovery import aws_cli_json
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
