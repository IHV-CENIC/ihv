"""Local-operator coverage for the direct-ODM retry Batch API adapter."""

from __future__ import annotations

import subprocess
from typing import Any

import scripts.retry_direct_odm_batch as retry_direct_odm_batch


def test_kubectl_adapter_reads_and_creates_jobs(monkeypatch) -> None:
    """The operator tool must not require the optional Kubernetes Python package."""

    calls: list[tuple[list[str], str | None]] = []

    def fake_run(
        args: list[str], **kwargs: Any
    ) -> subprocess.CompletedProcess[str]:
        calls.append((args, kwargs.get("input_text")))
        if "get" in args:
            return subprocess.CompletedProcess(args, 0, stdout='{"status": {}}', stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(retry_direct_odm_batch, "run_text_command", fake_run)
    api = retry_direct_odm_batch._KubectlBatchApi()

    assert api.read_namespaced_job(name="failed-job", namespace="ihv-cenic") == {"status": {}}
    api.create_namespaced_job(namespace="ihv-cenic", body={"metadata": {"name": "retry"}})

    assert calls == [
        (["kubectl", "-n", "ihv-cenic", "get", "job", "failed-job", "-o", "json"], None),
        (
            ["kubectl", "-n", "ihv-cenic", "create", "-f", "-"],
            '{"metadata": {"name": "retry"}}',
        ),
    ]


def test_kubectl_adapter_maps_not_found_to_batch_api_status(monkeypatch) -> None:
    """A missing retry Job remains creatable through the batch runner's existing protocol."""

    def fake_run(
        args: list[str], **_kwargs: Any
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args, 1, stdout="", stderr="Error from server (NotFound)"
        )

    monkeypatch.setattr(retry_direct_odm_batch, "run_text_command", fake_run)

    try:
        retry_direct_odm_batch._KubectlBatchApi().read_namespaced_job(
            name="missing", namespace="ihv-cenic"
        )
    except retry_direct_odm_batch._KubectlApiError as exc:
        assert exc.status == 404
    else:
        raise AssertionError("expected a Kubernetes-style not-found error")
