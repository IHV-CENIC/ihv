"""Local-operator coverage for the direct-ODM retry Batch API adapter."""

from __future__ import annotations

import subprocess
from typing import Any

import pytest

import ingestion.retry_direct_odm_batch as retry_direct_odm_batch


def test_kubectl_adapter_reads_and_creates_jobs(monkeypatch) -> None:
    """The operator tool must not require the optional Kubernetes Python package."""

    calls: list[tuple[str, object]] = []

    def fake_get(namespace: str, name: str) -> subprocess.CompletedProcess[str]:
        calls.append(("get", (namespace, name)))
        return subprocess.CompletedProcess([], 0, stdout='{"status": {}}', stderr="")

    def fake_create(
        namespace: str,
        body: dict[str, Any],
    ) -> subprocess.CompletedProcess[str]:
        calls.append(("create", (namespace, body)))
        return subprocess.CompletedProcess([], 0, stdout="", stderr="")

    monkeypatch.setattr(retry_direct_odm_batch, "run_kubectl_job_get", fake_get)
    monkeypatch.setattr(retry_direct_odm_batch, "run_kubectl_job_create", fake_create)
    api = retry_direct_odm_batch._KubectlBatchApi()

    assert api.read_namespaced_job(name="failed-job", namespace="ihv-cenic") == {"status": {}}
    api.create_namespaced_job(namespace="ihv-cenic", body={"metadata": {"name": "retry"}})

    assert calls == [
        ("get", ("ihv-cenic", "failed-job")),
        ("create", ("ihv-cenic", {"metadata": {"name": "retry"}})),
    ]


def test_kubectl_adapter_maps_not_found_to_batch_api_status(monkeypatch) -> None:
    """A missing retry Job remains creatable through the batch runner's existing protocol."""

    def fake_get(namespace: str, name: str) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            [namespace, name], 1, stdout="", stderr="Error from server (NotFound)"
        )

    monkeypatch.setattr(retry_direct_odm_batch, "run_kubectl_job_get", fake_get)

    try:
        retry_direct_odm_batch._KubectlBatchApi().read_namespaced_job(
            name="missing", namespace="ihv-cenic"
        )
    except retry_direct_odm_batch._KubectlApiError as exc:
        assert exc.status == 404
    else:
        raise AssertionError("expected a Kubernetes-style not-found error")


def test_cli_preflight_and_retry_share_a_required_token() -> None:
    common = [
        "--manifest",
        "/tmp/approval.json",
        "--report-root",
        "/tmp/reports",
        "--dataset-id",
        "legacy-rgb",
        "--reason",
        "check orientation",
    ]
    with pytest.raises(SystemExit):
        retry_direct_odm_batch.parse_args(common)
    assert retry_direct_odm_batch.parse_args(
        [*common, "--preflight-only", "--retry-token", "x"]
    ).preflight_only
    assert not retry_direct_odm_batch.parse_args(
        [*common, "--retry-token", "x"]
    ).preflight_only
