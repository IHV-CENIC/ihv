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
from tests.support.sorted_odm_pipeline_test_support import m3m_file_rows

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
    files = []
    for record in sets:
        # 1,384 captures of four band TIFFs and one RGB JPG, with 4 sidecars: 5,536 TIFFs.
        record.update(workspace_mode="cephfs_staged", file_count=1384 * 5 + 4)
        files += m3m_file_rows(str(record["relative_set_path"]), 1384)
    report["set_validation"]["sets"] = sets
    report["files"] = files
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


def _reach_dense(api: BatchApiDouble, args: dict[str, Any]) -> None:
    """Finish the sparse and depthmaps Jobs, so the batch tick submits the dense Job."""
    for stage in ("sparse", "depthmaps"):
        _finish(api, f"map-odm-{stage}-", "succeeded")
        advance_direct_odm_batch(**args)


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
    for stage in ("sparse", "depthmaps", "dense", "products"):
        execution = _execution(manifest_path)
        assert execution["state"] == "odm_submitted"
        assert execution["odm_stage"] == stage
        job = _processor_jobs(api)[-1]
        assert execution["direct_odm_job_name"] == job["metadata"]["name"]
        stages.append(job["metadata"]["labels"]["ihv.cenic/odm-stage"])
        _finish(api, f"map-odm-{stage}-", "succeeded")
        advance_direct_odm_batch(**args)

    execution = _execution(manifest_path)
    assert stages == ["sparse", "depthmaps", "dense", "products"]
    assert execution["state"] == "workspace_upload_submitted"
    assert execution["odm_stages_completed"] == ["sparse", "depthmaps", "dense", "products"]
    memory = [
        pod_spec_of(job)["containers"][0]["resources"]["requests"]["memory"]
        for job in _processor_jobs(api)
    ]
    assert memory == ["20Gi", "16Gi", "128Gi", "132Gi"]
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
    assert execution["odm_stage"] == "depthmaps"
    assert "waiting_for_processor_capacity" not in execution
    assert _processor_jobs(api)[-1]["metadata"]["labels"]["ihv.cenic/odm-stage"] == "depthmaps"


def test_a_failed_stage_keeps_its_workspace_and_the_retry_resumes_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed dense Job fails the entry at dense. The retry runs dense, then products."""
    args, api, manifest_path = _staged_batch(tmp_path, monkeypatch)
    _reach_dense(api, args)
    _finish(api, "map-odm-dense-", "failed")
    advance_direct_odm_batch(**args)
    execution = _execution(manifest_path)
    assert execution["state"] == "failed"
    assert execution["reason"] == "direct_odm_job_failed"
    assert execution["odm_stage"] == "dense"
    assert execution["odm_stages_completed"] == ["sparse", "depthmaps"]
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
    assert "IHV_OPENMVS_PHASE=fusion python3 run.py " in script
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
    assert execution["odm_stages_completed"] == ["sparse", "depthmaps", "dense"]
    assert _processor_jobs(api)[-1]["metadata"]["labels"]["ihv.cenic/odm-stage"] == "products"
    assert api.deleted == []


def _oom(api: BatchApiDouble, job: dict[str, Any]) -> None:
    """Fail one Job as its Pod failure policy does after an OOM kill of ``process``."""
    name = job["metadata"]["name"]
    api.states[(NAMESPACE, name)] = "failed"
    api.conditions[(NAMESPACE, name)] = [
        {
            "type": "Failed",
            "status": "True",
            "reason": "PodFailurePolicy",
            "message": f"Container process for pod {NAMESPACE}/{name}-x7k2p failed with exit "
            "code 137 matching FailJob rule at index 1",
        }
    ]


def _retry(api: BatchApiDouble, manifest_path: Path, tmp_path: Path, token: str) -> dict:
    """Run the targeted retry of the only candidate and return its new Job."""
    dataset_id = json.loads(manifest_path.read_text())["candidates"][0]["dataset_id"]
    batch_retries.retry_failed_direct_odm_entry(
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        dataset_id=dataset_id,
        retry_token=token,
        reason="dense stage ran out of memory",
        batch_api=api,
        retried_at="2026-12-23T22:00:00Z",
    )
    return api.created[-1]


def _memory(job: dict[str, Any]) -> str:
    """Return the memory request of a processor Job."""
    return pod_spec_of(job)["containers"][0]["resources"]["requests"]["memory"]


def test_an_oom_killed_stage_retries_with_half_more_memory_up_to_its_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exit 137 raises the stage by half on each retry, records it, and stops at the cap."""
    args, api, manifest_path = _staged_batch(tmp_path, monkeypatch)
    _reach_dense(api, args)
    dense = _processor_jobs(api)[-1]
    assert _memory(dense) == "128Gi"
    assert pod_spec_of(dense)["restartPolicy"] == "Never"
    assert dense["spec"]["podFailurePolicy"]["rules"][1]["onExitCodes"]["values"] == [137]

    sizes = []
    for attempt in range(3):
        _oom(api, _processor_jobs(api)[-1])
        advance_direct_odm_batch(**args)
        execution = _execution(manifest_path)
        assert execution["odm_stage_exit_code"] == 137
        retry = _retry(api, manifest_path, tmp_path, f"dense-oom-{attempt}")
        sizes.append(_memory(retry))
        history = _execution(manifest_path)["retry_history"][-1]
        assert history["previous_exit_code"] == 137
        assert "odm_stage_exit_code" not in _execution(manifest_path)

    assert sizes == ["192Gi", "256Gi", "256Gi"]
    assert history["memory_gib"] == {"from": 256, "to": 256, "at_cap": True}
    (candidate,) = json.loads(manifest_path.read_text())["candidates"]
    assert candidate["odm_stage_memory_gib"] == {"dense": 256}


def test_a_stage_that_fails_without_an_oom_kill_retries_at_the_same_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure that the policy did not mark keeps the fitted memory."""
    args, api, manifest_path = _staged_batch(tmp_path, monkeypatch)
    _reach_dense(api, args)
    dense = _processor_jobs(api)[-1]
    api.states[(NAMESPACE, dense["metadata"]["name"])] = "failed"
    api.conditions[(NAMESPACE, dense["metadata"]["name"])] = [
        {"type": "Failed", "status": "True", "reason": "BackoffLimitExceeded"}
    ]
    advance_direct_odm_batch(**args)
    assert "odm_stage_exit_code" not in _execution(manifest_path)

    retry = _retry(api, manifest_path, tmp_path, "dense-evicted")

    assert _memory(retry) == "128Gi"
    assert "memory_gib" not in _execution(manifest_path)["retry_history"][-1]
    assert "odm_stage_memory_gib" not in json.loads(manifest_path.read_text())["candidates"][0]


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


REVIEWED = "odm_heading_check_triangulation.json"


def _review_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[BatchApiDouble, Path]:
    """Fail the sparse Job of one staged set, as the review exit of its heading check does."""
    args, api, manifest_path = _staged_batch(tmp_path, monkeypatch)
    _finish(api, "map-odm-sparse-", "failed")
    advance_direct_odm_batch(**args)
    assert _execution(manifest_path)["odm_stage"] == "sparse"
    return api, manifest_path


def test_a_retry_after_a_review_stop_takes_the_reviewed_check_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The recipe changes reach the entry, the sparse retry, and the retry history."""
    api, manifest_path = _review_stop(tmp_path, monkeypatch)
    dataset_id = json.loads(manifest_path.read_text())["candidates"][0]["dataset_id"]
    changes = {"reviewed_heading_check": REVIEWED, "accept_heading_scatter": True}

    batch_retries.retry_failed_direct_odm_entry(
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        dataset_id=dataset_id,
        retry_token="reviewed-1229",
        reason="we accept the drift of flight 1",
        batch_api=api,
        retried_at="2026-12-29T18:00:00Z",
        recipe_changes=changes,
    )

    retry = api.created[-1]
    assert retry["metadata"]["labels"]["ihv.cenic/odm-stage"] == "sparse"
    script = pod_spec_of(retry)["containers"][0]["args"][0]
    assert f"/{REVIEWED}\n" in script
    assert "pose_gate.py --heading-check" not in script
    assert "/pose_gate.py --accept-scatter " in script
    (candidate,) = json.loads(manifest_path.read_text())["candidates"]
    assert {key: candidate[key] for key in changes} == changes
    assert candidate["execution"]["retry_history"][-1]["recipe_changes"] == changes
    (audit,) = (tmp_path / "direct-odm-batch" / "retry-audits").iterdir()
    assert json.loads(audit.read_text())["recipe_changes"] == changes


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"pose_recipe": "off"}, "a retry can change only"),
        ({"reviewed_heading_check": "gate.json"}, "reviewed_heading_check must be one of"),
        ({"accept_heading_scatter": True, "auto_promote": True}, "a retry can change only"),
    ],
)
def test_a_refused_recipe_change_submits_no_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changes: dict[str, Any], message: str
) -> None:
    """A field outside the recipe choices, or a bad choice, leaves the manifest as it was."""
    api, manifest_path = _review_stop(tmp_path, monkeypatch)
    before = manifest_path.read_text()
    created = len(api.created)
    dataset_id = json.loads(before)["candidates"][0]["dataset_id"]

    with pytest.raises(ValueError, match=message):
        batch_retries.retry_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=dataset_id,
            retry_token="reviewed-1229",
            reason="we accept the drift of flight 1",
            batch_api=api,
            recipe_changes=changes,
        )

    assert len(api.created) == created
    assert manifest_path.read_text() == before
