"""Failed direct-ODM orientation preflight retries and audit behavior."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import ingestion.odm.direct_odm_preflight_retries as direct_odm_preflight_retries
from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from tests.support.direct_odm_job_test_support import stage_node_affinity
from ingestion.odm.direct_odm_metadata_job import odm_retry_metadata_job_name
from tests.support.k8s_manifest_support import pod_spec_of


def test_failed_ceph_entry_can_request_orientation_preflight_without_processor(
    tmp_path: Path,
) -> None:
    """A failed entry gets an orientation metadata Job and an audit, but no manifest edit."""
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

    result = direct_odm_preflight_retries.preflight_failed_direct_odm_entry(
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
    assert pod_spec_of(job)["containers"][0]["name"] == "metadata"
    assert "ODM orientation ineligible" in pod_spec_of(job)["containers"][0]["args"][0]
    assert json.loads(manifest_path.read_text()) == manifest
    audit = tmp_path / "direct-odm-batch" / "orientation-preflight-audits"
    audit_files = list(audit.glob("*.json"))
    assert len(audit_files) == 1
    assert json.loads(audit_files[0].read_text())["status"] == "submitted"


def test_preflight_rejects_an_active_processor(tmp_path: Path) -> None:
    """Preflight refuses an entry whose processor Job still runs, with no writes."""
    manifest_path = tmp_path / "approval.json"
    entry = {
        "asset_class": "drone_rgb_image",
        "dataset_id": "legacy-rgb",
        "workspace_mode": "node_local",
        "execution": {
            "direct_odm_job_name": "map-odm-legacy-rgb",
            "state": "failed",
        },
    }
    manifest = {"candidates": [entry]}
    manifest_path.write_text(json.dumps(manifest))
    api = BatchApiDouble()
    api.states[("ihv-cenic", "map-odm-legacy-rgb")] = "running"

    with pytest.raises(ValueError, match="requires a terminal direct ODM Job"):
        direct_odm_preflight_retries.preflight_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id="legacy-rgb",
            retry_token="orientation-review-one",
            reason="review orientation",
            batch_api=api,
        )

    assert api.created == []
    assert json.loads(manifest_path.read_text()) == manifest


def test_node_local_preflight_downloads_sources_and_keeps_token_evidence(
    tmp_path: Path,
) -> None:
    """A node-local preflight downloads root images first and audits the excluded node."""
    dataset_id = "local-rgb"
    token = "orientation-review-one"
    metadata_name = odm_retry_metadata_job_name(dataset_id, token)
    manifest_path = tmp_path / "approval.json"
    manifest = {
        "candidates": [
            {
                "asset_class": "drone_rgb_image",
                "dataset_id": dataset_id,
                "file_count": 141,
                "set_prefix": "IHV/SORTED/example",
                "source_image_scope": "root_native_only",
                "total_size": 8 * 1024**3,
                "workspace_mode": "node_local",
                "execution": {
                    "direct_odm_job_name": "map-local-odm-failed",
                    "state": "failed",
                },
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest))
    api = BatchApiDouble()
    api.states[("ihv-cenic", "map-local-odm-failed")] = "failed"

    result = direct_odm_preflight_retries.preflight_failed_direct_odm_entry(
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        dataset_id=dataset_id,
        retry_token=token,
        reason="review all source pitches",
        excluded_node="hcc-chase-shor-c4705.unl.edu",
        batch_api=api,
    )

    assert result["job_name"] == metadata_name
    assert len(api.created) == 1
    pod = pod_spec_of(api.created[0])
    assert [container["name"] for container in pod["initContainers"]] == ["download"]
    assert pod["containers"][0]["name"] == "metadata"
    assert pod["volumes"][0] == {
        "name": "workspace",
        "emptyDir": {"sizeLimit": "64Gi"},
    }
    assert "--max-depth 1" in pod["initContainers"][0]["args"][0]
    assert "/odm-metadata/odm-local-rgb/" + metadata_name in (pod["containers"][0]["args"][0])
    assert pod["affinity"]["nodeAffinity"] == stage_node_affinity(
        "hcc-chase-shor-c4705.unl.edu"
    )
    assert json.loads(manifest_path.read_text()) == manifest
    audit = tmp_path / "direct-odm-batch" / "orientation-preflight-audits"
    assert json.loads(next(audit.glob("*.json")).read_text())["excluded_node"] == (
        "hcc-chase-shor-c4705.unl.edu"
    )


def test_preflight_records_an_existing_versioned_job_without_manifest_write(
    tmp_path: Path,
) -> None:
    """An existing successful preflight Job for the token is audited, not created again."""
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

    result = direct_odm_preflight_retries.preflight_failed_direct_odm_entry(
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
    """A failed audit write stops preflight before the Job is submitted."""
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

    monkeypatch.setattr(
        direct_odm_preflight_retries, "_write_json_object_atomically", fail_audit
    )
    with pytest.raises(OSError, match="audit path unavailable"):
        direct_odm_preflight_retries.preflight_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=dataset_id,
            retry_token="orientation-review-one",
            reason="check orientation",
            batch_api=api,
        )
    assert api.created == []


def test_preflight_rejects_a_token_used_by_an_earlier_processor(tmp_path: Path) -> None:
    """Preflight refuses a token that an earlier retry already used."""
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
        direct_odm_preflight_retries.preflight_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id="legacy-rgb",
            retry_token="used-token",
            reason="new orientation review",
            batch_api=api,
        )

    assert api.created == []
