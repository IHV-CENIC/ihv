"""Protect kubectl JSON decoding, Job arguments, and Kubernetes-style error status."""

from __future__ import annotations

import subprocess
from typing import Any

from k8s.jobs import kubectl_batch_api


def test_kubectl_adapter_reads_and_creates_jobs(monkeypatch) -> None:
    """The operator tool must not require the optional Kubernetes Python package."""

    calls: list[tuple[str, object]] = []

    def fake_get(namespace: str, name: str) -> subprocess.CompletedProcess[str]:
        """Record the selected Job and return captured JSON without running kubectl."""
        calls.append(("get", (namespace, name)))
        return subprocess.CompletedProcess([], 0, stdout='{"status": {}}', stderr="")

    def fake_create(
        namespace: str,
        body: dict[str, Any],
    ) -> subprocess.CompletedProcess[str]:
        """Record the exact creation namespace and manifest without running kubectl."""
        calls.append(("create", (namespace, body)))
        return subprocess.CompletedProcess([], 0, stdout="", stderr="")

    monkeypatch.setattr(kubectl_batch_api, "run_kubectl_job_get", fake_get)
    monkeypatch.setattr(kubectl_batch_api, "run_kubectl_job_create", fake_create)
    api = kubectl_batch_api.KubectlBatchApi()

    assert api.read_namespaced_job(name="failed-job", namespace="ihv-cenic") == {"status": {}}
    api.create_namespaced_job(namespace="ihv-cenic", body={"metadata": {"name": "retry"}})

    assert calls == [
        ("get", ("ihv-cenic", "failed-job")),
        ("create", ("ihv-cenic", {"metadata": {"name": "retry"}})),
    ]


def test_kubectl_adapter_maps_not_found_to_batch_api_status(monkeypatch) -> None:
    """A missing retry Job remains creatable through the batch runner's existing protocol."""

    def fake_get(namespace: str, name: str) -> subprocess.CompletedProcess[str]:
        """Return a captured Kubernetes NotFound failure without starting kubectl."""
        return subprocess.CompletedProcess(
            [namespace, name], 1, stdout="", stderr="Error from server (NotFound)"
        )

    monkeypatch.setattr(kubectl_batch_api, "run_kubectl_job_get", fake_get)

    try:
        kubectl_batch_api.KubectlBatchApi().read_namespaced_job(
            name="missing", namespace="ihv-cenic"
        )
    except kubectl_batch_api.KubectlApiError as exc:
        assert exc.status == 404
    else:
        raise AssertionError("expected a Kubernetes-style not-found error")
