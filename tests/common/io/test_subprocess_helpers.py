"""Regression tests for the shared subprocess helper module."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from common.io.subprocess_helpers import require_binary, run_text_command
from tests.support.subprocess_test_support import RecordingTextCommandRunner


REPO_ROOT = Path(__file__).resolve().parents[3]


def test_require_binary_returns_the_resolved_path(monkeypatch):
    """Return the executable location resolved from the caller's path."""
    monkeypatch.setattr(
        "common.io.subprocess_helpers.shutil.which", lambda _name: "/usr/bin/tool"
    )

    assert require_binary("tool") == "/usr/bin/tool"


def test_require_binary_reports_a_missing_executable(monkeypatch):
    """Raise a clear error when the requested executable is unavailable."""
    monkeypatch.setattr("common.io.subprocess_helpers.shutil.which", lambda _name: None)

    with pytest.raises(FileNotFoundError, match="tool"):
        require_binary("tool")


def test_run_text_command_uses_text_capture_defaults(monkeypatch):
    """Forward the shared text-capture defaults into ``subprocess.run``."""
    runner = RecordingTextCommandRunner(stdout="ok\n", stderr="warn\n")
    monkeypatch.setattr(subprocess, "run", runner)

    result = run_text_command(["tool", "arg"], input_text="payload")

    assert result.stdout == "ok\n"
    assert result.stderr == "warn\n"
    assert runner.calls[0].args == ["tool", "arg"]
    assert runner.calls[0].kwargs == {
        "check": False,
        "capture_output": True,
        "text": True,
        "input": "payload",
        "encoding": "utf-8",
        "errors": "replace",
    }


def test_run_text_command_honors_check_flag(monkeypatch):
    """Propagate the caller's ``check`` preference into ``subprocess.run``."""
    runner = RecordingTextCommandRunner(stdout="done")
    monkeypatch.setattr(subprocess, "run", runner)

    run_text_command(["tool"], check=True)

    assert runner.calls[0].kwargs == {
        "check": True,
        "capture_output": True,
        "text": True,
        "input": None,
        "encoding": "utf-8",
        "errors": "replace",
    }


def test_run_text_command_forwards_an_explicit_timeout(monkeypatch):
    """Pass a timeout through only when the caller explicitly supplies one."""
    runner = RecordingTextCommandRunner(stdout="done")
    monkeypatch.setattr(subprocess, "run", runner)

    run_text_command(["tool"], timeout=2.5)

    assert runner.calls[0].kwargs == {
        "check": False,
        "capture_output": True,
        "text": True,
        "input": None,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": 2.5,
    }
