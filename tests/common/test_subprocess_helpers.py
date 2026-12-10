"""Regression tests for the shared subprocess helper module and Python consumers."""

from __future__ import annotations

import base64
import importlib
import json
import subprocess
from pathlib import Path

import pytest

from common.io.subprocess_helpers import require_binary, run_text_command
from tests.support.subprocess_test_support import RecordingTextCommandRunner


REPO_ROOT = Path(__file__).resolve().parents[2]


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


def test_retry_k8s_job_uses_the_kubectl_owner(monkeypatch):
    """Route retry-job kubectl calls through the shared kubectl owner."""
    retry_k8s_job = importlib.import_module("k8s.jobs.retry_k8s_job")
    kubectl = importlib.import_module("common.io.kubectl")
    runner = RecordingTextCommandRunner(stdout='{"kind":"Job"}')
    monkeypatch.setattr(kubectl, "run_text_command", runner)

    job = retry_k8s_job.load_job("ns", "source-job")
    assert job == {"kind": "Job"}

    retry_k8s_job.create_job("ns", {"metadata": {"name": "new-job"}})

    assert [(call.args, call.kwargs.get("input_text")) for call in runner.calls] == [
        (["kubectl", "-n", "ns", "get", "job", "source-job", "-o", "json"], None),
        (["kubectl", "-n", "ns", "create", "-f", "-"], '{"metadata": {"name": "new-job"}}'),
    ]


def test_retry_k8s_job_main_returns_the_kubectl_exit_status(monkeypatch, capsys):
    """A failed Job read prints kubectl's error and returns its exit status."""
    retry_k8s_job = importlib.import_module("k8s.jobs.retry_k8s_job")
    kubectl = importlib.import_module("common.io.kubectl")
    runner = RecordingTextCommandRunner(returncode=3, stderr="Error from server (NotFound)\n")
    monkeypatch.setattr(kubectl, "run_text_command", runner)

    assert retry_k8s_job.main(["missing-job", "retry-job", "--namespace", "ns"]) == 3
    assert capsys.readouterr().err == "Error from server (NotFound)\n"


def test_retry_k8s_job_main_accepts_explicit_argv(monkeypatch):
    """Run the retry-job entrypoint with an explicit argument vector."""
    retry_k8s_job = importlib.import_module("k8s.jobs.retry_k8s_job")
    calls: dict[str, object] = {}
    loaded_job = {"metadata": {"name": "source-job"}}
    sanitized_job = {"metadata": {"name": "retry-job"}}

    def fake_load_job(namespace: str, source_job: str) -> dict[str, object]:
        calls["load"] = (namespace, source_job)
        return loaded_job

    def fake_sanitize_job(
        job: dict[str, object],
        new_job: str,
        backoff_limit: int | None,
    ) -> dict[str, object]:
        calls["sanitize"] = (job, new_job, backoff_limit)
        return sanitized_job

    def fake_create_job(namespace: str, job: dict[str, object]) -> None:
        calls["create"] = (namespace, job)

    monkeypatch.setattr(retry_k8s_job, "load_job", fake_load_job)
    monkeypatch.setattr(retry_k8s_job, "sanitize_job", fake_sanitize_job)
    monkeypatch.setattr(retry_k8s_job, "create_job", fake_create_job)

    exit_code = retry_k8s_job.main(
        [
            "source-job",
            "retry-job",
            "--namespace",
            "ihv-cenic",
            "--backoff-limit",
            "2",
        ]
    )

    assert exit_code == 0
    assert calls == {
        "load": ("ihv-cenic", "source-job"),
        "sanitize": (loaded_job, "retry-job", 2),
        "create": ("ihv-cenic", sanitized_job),
    }


def test_check_registry_access_reads_the_secret_through_the_kubectl_owner(monkeypatch, capsys):
    """Read the registry Secret through the shared kubectl owner and its text runner."""
    check_registry_access = importlib.import_module("k8s.dev.check_registry_access")
    kubectl = importlib.import_module("common.io.kubectl")
    secret_payload = {
        "data": {
            ".dockerconfigjson": base64.b64encode(
                json.dumps(
                    {
                        "auths": {
                            "gitlab-registry.nrp-nautilus.io": {
                                "username": "gitlab-user",
                                "password": "token-value",
                            }
                        }
                    }
                ).encode("utf-8")
            ).decode("utf-8")
        }
    }
    fetch_calls: list[tuple[str, str]] = []
    runner = RecordingTextCommandRunner(stdout=json.dumps(secret_payload))
    monkeypatch.setattr(kubectl, "run_text_command", runner)

    def fake_fetch(url: str, token: str) -> tuple[int, str]:
        """Record GitLab API requests and return deterministic probe responses."""
        fetch_calls.append((url, token))
        if url.endswith("/projects/ihv-cenic%2Fihv"):
            return (
                200,
                json.dumps(
                    {
                        "id": 42,
                        "path_with_namespace": "ihv-cenic/ihv",
                        "container_registry_enabled": True,
                        "container_registry_access_level": "enabled",
                    }
                ),
            )
        return (200, json.dumps([{"path": "repo", "status": "ready", "location": "loc"}]))

    monkeypatch.setattr(check_registry_access, "fetch", fake_fetch)

    exit_code = check_registry_access.main()
    assert runner.calls[0].args == [
        "kubectl",
        "-n",
        "ihv-cenic",
        "get",
        "secret",
        "gitlab-registry-push",
        "-o",
        "json",
    ]

    assert exit_code == 0
    assert [token for _, token in fetch_calls] == ["token-value", "token-value"]
    output = capsys.readouterr().out
    assert "PROJECT_STATUS 200" in output
    assert "REPOS_COUNT 1" in output
