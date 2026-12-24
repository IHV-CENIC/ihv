"""Batch lifecycle of a staged direct-ODM processor: stage order, failure, and retry."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ingestion.odm.direct import batch_retries
from ingestion.odm.runner import advance_direct_odm_batch
from tests.support.direct_odm_batch_runner_test_support import (
    BatchApiDouble,
    ready_sorted_metadata_report,
)
from tests.support.k8s_manifest_support import pod_spec_of

NAMESPACE = "ihv-cenic"


def _staged_batch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    asset_class: str = "drone_multispectral",
) -> tuple[dict[str, Any], BatchApiDouble, Path]:
    """Approve one staged set and run its download and metadata Jobs to success.

    Returns:
        The runner arguments, the Kubernetes double, and the approval manifest path.
    """
    report = ready_sorted_metadata_report()
    sets = [s for s in report["set_validation"]["sets"] if s["asset_class"] == asset_class]
    for record in sets:
        record.update(workspace_mode="cephfs_staged", processing_file_count=5536)
    report["set_validation"]["sets"] = sets
    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(json.dumps(report), encoding="utf-8")
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    api = BatchApiDouble()
    monkeypatch.setattr(
        "ingestion.odm.direct.batch_transitions._public_asset_is_available",
        lambda _uri: False,
    )
    args: dict[str, Any] = {
        "metadata_report_path": metadata_path,
        "approval_manifest_path": manifest_path,
        "report_root": tmp_path,
        "approved_by": "operator@example.com",
        "create_approval": True,
        "submit": True,
        "store_kind": "local",
        "store_root": tmp_path / "catalog",
        "batch_api": api,
    }
    advance_direct_odm_batch(**args)
    args["create_approval"] = False
    for prefix in ("map-download-", "map-odm-metadata-"):
        _finish(api, prefix, "succeeded")
        advance_direct_odm_batch(**args)
    return args, api, manifest_path


def _finish(api: BatchApiDouble, prefix: str, state: str) -> None:
    """Set every created Job whose name starts with ``prefix`` to ``state``."""
    for job in api.created:
        if job["metadata"]["name"].startswith(prefix):
            api.states[(NAMESPACE, job["metadata"]["name"])] = state


def _execution(manifest_path: Path) -> dict[str, Any]:
    """Return the execution record of the only candidate."""
    (candidate,) = json.loads(manifest_path.read_text(encoding="utf-8"))["candidates"]
    return candidate["execution"]


def _processor_jobs(api: BatchApiDouble) -> list[dict[str, Any]]:
    """Return the created processor Jobs in order."""
    return [
        job
        for job in api.created
        if job["metadata"]["labels"].get("ihv.cenic/stage") == "direct-odm"
    ]


def test_a_staged_entry_runs_its_stage_jobs_in_order_then_uploads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each stage Job starts after the one before succeeds, and the last one starts upload."""
    args, api, manifest_path = _staged_batch(tmp_path, monkeypatch)
    stages = []
    for stage in ("sparse", "dense", "products"):
        execution = _execution(manifest_path)
        assert execution["state"] == "odm_submitted"
        assert execution["odm_stage"] == stage
        job = _processor_jobs(api)[-1]
        assert execution["direct_odm_job_name"] == job["metadata"]["name"]
        stages.append(job["metadata"]["labels"]["ihv.cenic/odm-stage"])
        _finish(api, f"map-odm-{stage}-", "succeeded")
        advance_direct_odm_batch(**args)

    execution = _execution(manifest_path)
    assert stages == ["sparse", "dense", "products"]
    assert execution["state"] == "workspace_upload_submitted"
    assert execution["odm_stages_completed"] == ["sparse", "dense", "products"]
    memory = [
        pod_spec_of(job)["containers"][0]["resources"]["requests"]["memory"]
        for job in _processor_jobs(api)
    ]
    assert memory == ["24Gi", "128Gi", "112Gi"]
    assert any(job["metadata"]["name"].startswith("map-upload-") for job in api.created)
    assert api.deleted == []


def test_a_finished_stage_waits_for_a_processor_slot_and_outlives_its_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no slot the next stage waits. A removed Job of a recorded stage still counts."""
    args, api, manifest_path = _staged_batch(tmp_path, monkeypatch)
    slots = {"free": False}
    monkeypatch.setattr(
        "ingestion.odm.direct.batch_transitions._processor_slot_available",
        lambda _api, _name: slots["free"],
    )
    _finish(api, "map-odm-sparse-", "succeeded")
    advance_direct_odm_batch(**args)
    execution = _execution(manifest_path)
    assert execution["waiting_for_processor_capacity"] is True
    assert execution["odm_stage"] == "sparse"
    assert execution["odm_stages_completed"] == ["sparse"]
    api.states.pop((NAMESPACE, execution["direct_odm_job_name"]))

    slots["free"] = True
    advance_direct_odm_batch(**args)

    execution = _execution(manifest_path)
    assert execution["odm_stage"] == "dense"
    assert "waiting_for_processor_capacity" not in execution
    assert _processor_jobs(api)[-1]["metadata"]["labels"]["ihv.cenic/odm-stage"] == "dense"


def test_a_failed_stage_keeps_its_workspace_and_the_retry_resumes_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed dense Job fails the entry at dense. The retry runs dense, then products."""
    args, api, manifest_path = _staged_batch(tmp_path, monkeypatch)
    _finish(api, "map-odm-sparse-", "succeeded")
    advance_direct_odm_batch(**args)
    _finish(api, "map-odm-dense-", "failed")
    advance_direct_odm_batch(**args)
    execution = _execution(manifest_path)
    assert execution["state"] == "failed"
    assert execution["reason"] == "direct_odm_job_failed"
    assert execution["odm_stage"] == "dense"
    assert execution["odm_stages_completed"] == ["sparse"]
    assert api.deleted == []
    dataset_id = json.loads(manifest_path.read_text())["candidates"][0]["dataset_id"]

    result = batch_retries.retry_failed_direct_odm_entry(
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        dataset_id=dataset_id,
        retry_token="dense-oom-1223",
        reason="dense stage ran out of memory",
        batch_api=api,
        retried_at="2026-12-23T22:00:00Z",
    )

    retry = api.created[-1]
    assert result["state"] == "odm_submitted"
    assert retry["metadata"]["name"] == result["job_name"]
    assert retry["metadata"]["name"].startswith("map-odm-retry-")
    assert retry["metadata"]["labels"]["ihv.cenic/odm-stage"] == "dense"
    script = pod_spec_of(retry)["containers"][0]["args"][0]
    assert "--end-with odm_filterpoints" in script
    assert "pose_gate.py --heading-check" not in script
    execution = _execution(manifest_path)
    assert execution["odm_stage"] == "dense"
    assert execution["retry_history"][-1]["odm_stage"] == "dense"
    assert execution["retry_history"][-1]["reused_cephfs_workspace"] is True

    api.states[(NAMESPACE, retry["metadata"]["name"])] = "succeeded"
    advance_direct_odm_batch(**args)

    execution = _execution(manifest_path)
    assert execution["odm_stage"] == "products"
    assert execution["odm_stages_completed"] == ["sparse", "dense"]
    assert _processor_jobs(api)[-1]["metadata"]["labels"]["ihv.cenic/odm-stage"] == "products"
    assert api.deleted == []


def test_a_staged_rgb_entry_fails_before_any_processor_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stage sizes come from multispectral runs, so an RGB entry stops with a reason."""
    _args, api, manifest_path = _staged_batch(
        tmp_path, monkeypatch, asset_class="drone_rgb_image"
    )

    execution = _execution(manifest_path)
    assert execution["state"] == "failed"
    assert execution["reason"] == "staged_processor_needs_multispectral"
    assert _processor_jobs(api) == []
