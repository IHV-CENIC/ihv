"""Protect kubectl Job arguments, JSON decoding, and Kubernetes-style error status."""

from __future__ import annotations

import pytest

from common.io import kubectl
from ingestion.kubernetes import kubectl_batch_api
from tests.support.subprocess_test_support import (
    RecordingTextCommandRunner,
    SequencedTextCommandRunner,
    TextCommandResult,
)


def test_kubectl_adapter_reads_and_creates_jobs(monkeypatch) -> None:
    """The operator tool must not require the optional Kubernetes Python package."""

    runner = SequencedTextCommandRunner(
        results=[
            TextCommandResult(stdout='{"status": {}}'),
            TextCommandResult(stdout="job.batch/retry created\n"),
        ]
    )
    monkeypatch.setattr(kubectl, "run_text_command", runner)
    api = kubectl_batch_api.KubectlBatchApi()

    assert api.read_namespaced_job(name="failed-job", namespace="ihv-cenic") == {"status": {}}
    api.create_namespaced_job(namespace="ihv-cenic", body={"metadata": {"name": "retry"}})

    assert [(call.args, call.kwargs.get("input_text")) for call in runner.calls] == [
        (["kubectl", "-n", "ihv-cenic", "get", "job", "failed-job", "-o", "json"], None),
        (
            ["kubectl", "-n", "ihv-cenic", "create", "-f", "-"],
            '{"metadata": {"name": "retry"}}',
        ),
    ]


def test_kubectl_adapter_maps_not_found_to_batch_api_status(monkeypatch) -> None:
    """A missing retry Job remains creatable through the batch runner's existing protocol."""

    monkeypatch.setattr(
        kubectl,
        "run_text_command",
        RecordingTextCommandRunner(returncode=1, stderr="Error from server (NotFound)\n"),
    )

    with pytest.raises(kubectl_batch_api.KubectlApiError) as caught:
        kubectl_batch_api.KubectlBatchApi().read_namespaced_job(
            name="missing", namespace="ihv-cenic"
        )

    assert caught.value.status == 404
    assert str(caught.value) == "Error from server (NotFound)"


@pytest.mark.parametrize(
    ("stderr", "status"),
    [("Error from server (AlreadyExists): jobs.batch exists", 409), ("", 1)],
)
def test_kubectl_adapter_maps_create_failures(monkeypatch, stderr: str, status: int) -> None:
    """A duplicate create keeps status 409, and other failures keep status 1."""

    monkeypatch.setattr(
        kubectl, "run_text_command", RecordingTextCommandRunner(returncode=1, stderr=stderr)
    )

    with pytest.raises(kubectl_batch_api.KubectlApiError) as caught:
        kubectl_batch_api.KubectlBatchApi().create_namespaced_job(
            namespace="ihv-cenic", body={"metadata": {"name": "retry"}}
        )

    assert caught.value.status == status
