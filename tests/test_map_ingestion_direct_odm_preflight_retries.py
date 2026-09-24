"""Failed direct-ODM orientation preflight retries and audit behavior."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import ingestion.direct_odm_batch_retries as direct_odm_batch_retries
from direct_odm_batch_runner_test_support import BatchApiDouble
from ingestion.direct_odm_metadata_job import odm_retry_metadata_job_name


def test_failed_ceph_entry_can_request_orientation_preflight_without_processor(
    tmp_path: Path,
) -> None:
    dataset_id = "legacy-rgb"
    manifest_path = tmp_path / "approval.json"
    manifest = {
        "candidates": [
            {
                "asset_class": "drone_rgb_image",
                "dataset_id": dataset_id,
                "execution": {
                    "direct_odm_job_name": "map-odm-legacy-rgb",
                    "reason": "direct_odm_job_failed",
                    "state": "failed",
                    "odm_metadata_job_name": "map-odm-metadata-legacy-rgb",
                },
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest))
    api = BatchApiDouble()
    api.states[("ihv-cenic", "map-odm-legacy-rgb")] = "failed"

    result = direct_odm_batch_retries.preflight_failed_direct_odm_entry(
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        dataset_id=dataset_id,
        retry_token="orientation-review-one",
        reason="verify orientation before a retry",
        batch_api=api,
        submitted_at="2026-09-24T16:00:00Z",
    )

    assert result == {
        "dataset_id": dataset_id,
        "job_name": odm_retry_metadata_job_name(dataset_id, "orientation-review-one"),
        "state": "failed",
    }
    assert len(api.created) == 1
    job = api.created[0]
    assert job["metadata"]["name"] == odm_retry_metadata_job_name(
        dataset_id, "orientation-review-one"
    )
    assert job["spec"]["template"]["spec"]["containers"][0]["name"] == "metadata"
    assert (
        "ODM orientation ineligible"
        in job["spec"]["template"]["spec"]["containers"][0]["args"][0]
    )
    assert json.loads(manifest_path.read_text()) == manifest
    audit = tmp_path / "direct-odm-batch" / "orientation-preflight-audits"
    audit_files = list(audit.glob("*.json"))
    assert len(audit_files) == 1
    assert json.loads(audit_files[0].read_text())["status"] == "submitted"


@pytest.mark.parametrize(
    "workspace_mode,previous_state", [("node_local", "failed"), ("", "running")]
)
def test_preflight_rejects_local_or_active_workspace(
    tmp_path: Path, workspace_mode: str, previous_state: str
) -> None:
    manifest_path = tmp_path / "approval.json"
    entry = {
        "asset_class": "drone_rgb_image",
        "dataset_id": "legacy-rgb",
        "workspace_mode": workspace_mode,
        "execution": {
            "direct_odm_job_name": "map-odm-legacy-rgb",
            "state": "failed",
        },
    }
    manifest = {"candidates": [entry]}
    manifest_path.write_text(json.dumps(manifest))
    api = BatchApiDouble()
    api.states[("ihv-cenic", "map-odm-legacy-rgb")] = previous_state

    with pytest.raises(
        ValueError, match="requires a (fresh source download|terminal direct ODM Job)"
    ):
        direct_odm_batch_retries.preflight_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id="legacy-rgb",
            retry_token="orientation-review-one",
            reason="review orientation",
            batch_api=api,
        )

    assert api.created == []
    assert json.loads(manifest_path.read_text()) == manifest


def test_preflight_records_an_existing_versioned_job_without_manifest_write(
    tmp_path: Path,
) -> None:
    dataset_id = "legacy-rgb"
    manifest_path = tmp_path / "approval.json"
    manifest = {
        "candidates": [
            {
                "asset_class": "drone_rgb_image",
                "dataset_id": dataset_id,
                "execution": {
                    "direct_odm_job_name": "map-odm-legacy-rgb",
                    "state": "failed",
                },
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest))
    api = BatchApiDouble()
    api.states[("ihv-cenic", "map-odm-legacy-rgb")] = "failed"
    api.states[
        ("ihv-cenic", odm_retry_metadata_job_name(dataset_id, "orientation-review-one"))
    ] = "succeeded"

    result = direct_odm_batch_retries.preflight_failed_direct_odm_entry(
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        dataset_id=dataset_id,
        retry_token="orientation-review-one",
        reason="check orientation",
        batch_api=api,
    )

    assert result["job_name"] == odm_retry_metadata_job_name(
        dataset_id, "orientation-review-one"
    )
    assert api.created == []
    assert json.loads(manifest_path.read_text()) == manifest
    audit = tmp_path / "direct-odm-batch" / "orientation-preflight-audits"
    assert json.loads(next(audit.glob("*.json")).read_text())["status"] == (
        "existing_succeeded"
    )


def test_preflight_writes_audit_intent_before_submitting_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dataset_id = "legacy-rgb"
    manifest_path = tmp_path / "approval.json"
    manifest_path.write_text(
        json.dumps(
            {
                "candidates": [
                    {
                        "asset_class": "drone_rgb_image",
                        "dataset_id": dataset_id,
                        "execution": {
                            "direct_odm_job_name": "map-odm-legacy-rgb",
                            "state": "failed",
                        },
                    }
                ]
            }
        )
    )
    api = BatchApiDouble()
    api.states[("ihv-cenic", "map-odm-legacy-rgb")] = "failed"

    def fail_audit(*_args: object, **_kwargs: object) -> None:
        raise OSError("audit path unavailable")

    monkeypatch.setattr(direct_odm_batch_retries, "_write_json_object_atomically", fail_audit)
    with pytest.raises(OSError, match="audit path unavailable"):
        direct_odm_batch_retries.preflight_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=dataset_id,
            retry_token="orientation-review-one",
            reason="check orientation",
            batch_api=api,
        )
    assert api.created == []


def test_preflight_rejects_a_token_used_by_an_earlier_processor(tmp_path: Path) -> None:
    manifest_path = tmp_path / "approval.json"
    manifest_path.write_text(
        json.dumps(
            {
                "candidates": [
                    {
                        "dataset_id": "legacy-rgb",
                        "execution": {
                            "direct_odm_job_name": "map-odm-failed-again",
                            "retry_history": [{"retry_token": "used-token"}],
                            "state": "failed",
                        },
                    }
                ]
            }
        )
    )
    api = BatchApiDouble()

    with pytest.raises(ValueError, match="token was already used"):
        direct_odm_batch_retries.preflight_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id="legacy-rgb",
            retry_token="used-token",
            reason="new orientation review",
            batch_api=api,
        )

    assert api.created == []
