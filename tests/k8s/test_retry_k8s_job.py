"""Tests for the retry-Job command: kubectl calls, exit status, and explicit arguments."""

from __future__ import annotations

from common.io import kubectl
from k8s.jobs import retry_k8s_job
from tests.support.subprocess_test_support import RecordingTextCommandRunner


def test_retry_k8s_job_uses_the_kubectl_owner(monkeypatch):
    """Route retry-job kubectl calls through the shared kubectl owner."""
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
    runner = RecordingTextCommandRunner(returncode=3, stderr="Error from server (NotFound)\n")
    monkeypatch.setattr(kubectl, "run_text_command", runner)

    assert retry_k8s_job.main(["missing-job", "retry-job", "--namespace", "ns"]) == 3
    assert capsys.readouterr().err == "Error from server (NotFound)\n"


def test_retry_k8s_job_main_accepts_explicit_argv(monkeypatch):
    """Run the retry-job entrypoint with an explicit argument vector."""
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
