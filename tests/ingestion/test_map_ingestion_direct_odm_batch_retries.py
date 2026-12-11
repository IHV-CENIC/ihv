"""Direct-ODM publication and operator-selected retry regressions."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import ingestion.odm.direct_odm_batch_publication as direct_odm_batch_publication
import ingestion.odm.direct_odm_batch_retries as direct_odm_batch_retries
from tests.support.direct_odm_batch_runner_test_support import (
    BatchApiDouble,
    ready_sorted_metadata_report,
)
from ingestion.odm.direct_odm_batch_runner import advance_direct_odm_batch
from ingestion.odm.direct_odm_metadata_job import odm_retry_metadata_job_name
from tests.support.k8s_manifest_support import pod_spec_of


def test_failed_cog_jobs_are_deleted_and_resubmitted_with_a_bounded_retry(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """A failed publication Job advances through a durable replacement state."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(
        json.dumps(ready_sorted_metadata_report()),
        encoding="utf-8",
    )
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    api = BatchApiDouble()
    monkeypatch.setattr(
        "ingestion.odm.direct_odm_batch_transitions._public_asset_is_available",
        lambda _uri: False,
    )
    # This lifecycle double models completed uploads without creating ODM report objects.
    monkeypatch.setattr(
        direct_odm_batch_publication, "_gate_odm_geometry", lambda *_args: True
    )
    args = {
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
    for job in api.created:
        api.states[("ihv-cenic", job["metadata"]["name"])] = "succeeded"
    args["create_approval"] = False
    advance_direct_odm_batch(**args)
    for job in api.created:
        if job["metadata"]["name"].startswith("map-odm-metadata-"):
            api.states[("ihv-cenic", job["metadata"]["name"])] = "succeeded"
    advance_direct_odm_batch(**args)
    for job in api.created:
        if job["metadata"]["name"].startswith("map-odm-"):
            api.states[("ihv-cenic", job["metadata"]["name"])] = "succeeded"
    advance_direct_odm_batch(**args)
    for job in api.created:
        if job["metadata"]["name"].startswith("map-upload-"):
            api.states[("ihv-cenic", job["metadata"]["name"])] = "succeeded"
    advance_direct_odm_batch(**args)
    for job in api.created:
        if job["metadata"]["name"].startswith("map-cog-"):
            api.states[("ihv-cenic", job["metadata"]["name"])] = "failed"

    retry_queued = advance_direct_odm_batch(**args)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert retry_queued["summary"]["candidate_states"] == {"cog_retry_queued": 2}
    assert len(api.deleted) == 2
    assert all(name.startswith("map-cog-") for _namespace, name in api.deleted)
    assert all(
        entry["execution"]["publication_retry_attempts"] == {"cog": 1}
        for entry in manifest["candidates"]
    )

    resubmitted = advance_direct_odm_batch(**args)

    assert resubmitted["summary"]["candidate_states"] == {"cog_submitted": 2}
    cogs = [job for job in api.created if job["metadata"]["name"].startswith("map-cog-")]
    assert len(cogs) == 4


def test_failed_workspace_upload_is_deleted_and_resubmitted(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """A failed low-resource workspace upload cannot strand a completed ODM run."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(
        json.dumps(ready_sorted_metadata_report()),
        encoding="utf-8",
    )
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    api = BatchApiDouble()
    monkeypatch.setattr(
        "ingestion.odm.direct_odm_batch_transitions._public_asset_is_available",
        lambda _uri: False,
    )
    args = {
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
    for job in api.created:
        api.states[("ihv-cenic", job["metadata"]["name"])] = "succeeded"
    args["create_approval"] = False
    advance_direct_odm_batch(**args)
    for job in api.created:
        if job["metadata"]["name"].startswith("map-odm-metadata-"):
            api.states[("ihv-cenic", job["metadata"]["name"])] = "succeeded"
    advance_direct_odm_batch(**args)
    for job in api.created:
        if job["metadata"]["name"].startswith("map-odm-"):
            api.states[("ihv-cenic", job["metadata"]["name"])] = "succeeded"
    advance_direct_odm_batch(**args)
    for job in api.created:
        if job["metadata"]["name"].startswith("map-upload-"):
            api.states[("ihv-cenic", job["metadata"]["name"])] = "failed"

    retry_queued = advance_direct_odm_batch(**args)

    assert retry_queued["summary"]["candidate_states"] == {"workspace_upload_retry_queued": 2}
    assert len(api.deleted) == 2
    assert all(name.startswith("map-upload-") for _namespace, name in api.deleted)

    resubmitted = advance_direct_odm_batch(**args)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert resubmitted["summary"]["candidate_states"] == {"workspace_upload_submitted": 2}
    assert all(
        entry["execution"]["publication_retry_attempts"] == {"workspace_upload": 1}
        for entry in manifest["candidates"]
    )


def test_publication_retry_stops_after_the_bounded_attempt_limit(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Publication retries surface an actionable terminal state instead of looping forever."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(
        json.dumps(ready_sorted_metadata_report()),
        encoding="utf-8",
    )
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    manifest_path.write_text(
        json.dumps(
            {
                "candidates": [
                    {
                        "dataset_id": "drone-multispectral-20260717-h4-dji-ms",
                        "relative_set_path": "H4/2026-07-17/m3m/DJI_MS",
                        "execution": {
                            "state": "cog_submitted",
                            "cog_job_name": ("map-cog-drone-multispectral-20260717-h4-dji-ms"),
                            "cog_job_namespace": "ihv-cenic",
                            "publication_retry_attempts": {"cog": 2},
                            "report_paths": {},
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    api = BatchApiDouble()
    api.states[("ihv-cenic", "map-cog-drone-multispectral-20260717-h4-dji-ms")] = "failed"
    monkeypatch.setattr(
        "ingestion.odm.direct_odm_batch_transitions._public_asset_is_available",
        lambda _uri: False,
    )

    result = advance_direct_odm_batch(
        metadata_report_path=metadata_path,
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        approved_by="operator@example.com",
        create_approval=False,
        submit=True,
        store_kind="local",
        store_root=tmp_path / "catalog",
        batch_api=api,
    )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert result["summary"]["candidate_states"] == {"failed": 1}
    assert manifest["candidates"][0]["execution"]["reason"] == (
        "fullres_cog_job_failed_auto_retry_exhausted"
    )
    assert api.deleted == []


def test_missing_cog_job_reenters_the_durable_publication_retry_queue(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """A removed COG Job cannot leave its approved entry permanently submitted."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(
        json.dumps(ready_sorted_metadata_report()),
        encoding="utf-8",
    )
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    manifest_path.write_text(
        json.dumps(
            {
                "candidates": [
                    {
                        "dataset_id": "drone-multispectral-20260717-h4-dji-ms",
                        "relative_set_path": "H4/2026-07-17/m3m/DJI_MS",
                        "execution": {
                            "state": "cog_submitted",
                            "cog_job_name": ("map-cog-drone-multispectral-20260717-h4-dji-ms"),
                            "cog_job_namespace": "ihv-cenic",
                            "report_paths": {},
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "ingestion.odm.direct_odm_batch_transitions._public_asset_is_available",
        lambda _uri: False,
    )

    result = advance_direct_odm_batch(
        metadata_report_path=metadata_path,
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        approved_by="operator@example.com",
        create_approval=False,
        submit=True,
        store_kind="local",
        store_root=tmp_path / "catalog",
        batch_api=BatchApiDouble(),
    )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert result["summary"]["candidate_states"] == {"cog_retry_queued": 1}
    execution = manifest["candidates"][0]["execution"]
    assert execution["reason"] == "fullres_cog_job_missing"
    assert execution["publication_retry_attempts"] == {"cog": 1}


def test_publication_owner_rejects_unknown_state_before_rendering_a_job() -> None:
    """A malformed direct call cannot silently create a publication Job."""

    api = BatchApiDouble()
    transition = SimpleNamespace(state="unexpected_publication_state")

    with pytest.raises(ValueError, match="unsupported direct-ODM publication state"):
        direct_odm_batch_publication.advance_publication_state(transition)

    assert api.created == []
    assert api.deleted == []


def test_targeted_direct_odm_retry_keeps_failure_evidence_and_reuses_workspace(
    tmp_path: Path,
) -> None:
    """One operator-selected retry gets a new Job and a durable manifest/audit trail."""

    dataset_id = "drone-multispectral-20251216-h4-dji-202512161333-007"
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    manifest_path.write_text(
        json.dumps(
            {
                "candidates": [
                    {
                        "asset_class": "drone_multispectral",
                        "dataset_id": dataset_id,
                        "set_prefix": "IHV/SORTED/BLOCKS/H4/2025-12-16/m3m/DJI_MS",
                        "execution": {
                            "direct_odm_job_name": "map-odm-original-failure",
                            "direct_odm_job_namespace": "ihv-cenic",
                            "odm_metadata_job_name": "map-odm-metadata-legacy-h4",
                            "odm_metadata_job_namespace": "legacy-namespace",
                            "reason": "direct_odm_job_failed",
                            "state": "failed",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    api = BatchApiDouble()
    api.states[("ihv-cenic", "map-odm-original-failure")] = "failed"
    api.states[
        (
            "ihv-cenic",
            odm_retry_metadata_job_name(dataset_id, "gdal-toolchain-20260721"),
        )
    ] = "succeeded"

    result = direct_odm_batch_retries.retry_failed_direct_odm_entry(
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        dataset_id=dataset_id,
        retry_token="gdal-toolchain-20260721",
        reason="pinned-gdal-toolchain-after-missing-gdalbuildvrt",
        batch_api=api,
        retried_at="2026-07-21T17:00:00Z",
    )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    execution = manifest["candidates"][0]["execution"]
    retry = api.created[0]
    assert result == {
        "dataset_id": dataset_id,
        "job_name": retry["metadata"]["name"],
        "state": "odm_submitted",
    }
    assert retry["metadata"]["name"].startswith("map-odm-retry-")
    assert retry["metadata"]["labels"]["ihv.cenic/retry-of"] == "map-odm-original-failure"
    assert pod_spec_of(retry)["containers"][0]["image"] == ("docker.io/opendronemap/odm:3.6.2")
    assert api.deleted == []
    assert execution["state"] == "odm_submitted"
    assert execution["direct_odm_job_name"] == retry["metadata"]["name"]
    assert execution["retry_history"][-1] == {
        "at": "2026-07-21T17:00:00Z",
        "job_name": retry["metadata"]["name"],
        "job_namespace": "ihv-cenic",
        "previous_job_name": "map-odm-original-failure",
        "previous_job_namespace": "ihv-cenic",
        "previous_reason": "direct_odm_job_failed",
        "previous_state": "failed",
        "reason": "pinned-gdal-toolchain-after-missing-gdalbuildvrt",
        "retry_token": "gdal-toolchain-20260721",
        "reused_cephfs_workspace": True,
    }
    audit = (
        tmp_path
        / "direct-odm-batch"
        / "retry-audits"
        / "2026-07-21T170000Z-gdal-toolchain-20260721.json"
    )
    assert (
        json.loads(audit.read_text(encoding="utf-8"))["created_job"]
        == retry["metadata"]["name"]
    )


def test_targeted_retry_refuses_legacy_metadata_without_orientation_proof(
    tmp_path: Path,
) -> None:
    """A legacy metadata Job without orientation proof blocks the retry with no writes."""
    dataset_id = "legacy-rgb"
    manifest_path = tmp_path / "approval.json"
    manifest = {
        "candidates": [
            {
                "dataset_id": dataset_id,
                "execution": {
                    "direct_odm_job_name": "map-odm-legacy-rgb",
                    "state": "failed",
                    "odm_metadata_job_name": "map-odm-metadata-legacy-rgb",
                },
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest))
    api = BatchApiDouble()
    api.states[("ihv-cenic", "map-odm-metadata-legacy-rgb")] = "succeeded"

    with pytest.raises(ValueError, match="successful orientation metadata Job"):
        direct_odm_batch_retries.retry_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=dataset_id,
            retry_token="retry-one",
            reason="review pending",
            batch_api=api,
        )

    assert api.created == []
    assert json.loads(manifest_path.read_text()) == manifest


def test_legacy_retry_requires_the_matching_preflight_token(tmp_path: Path) -> None:
    """A preflight Job for another token cannot unlock a legacy retry."""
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
    api.states[("ihv-cenic", odm_retry_metadata_job_name(dataset_id, "old-token"))] = (
        "succeeded"
    )

    with pytest.raises(ValueError, match="successful orientation metadata Job"):
        direct_odm_batch_retries.retry_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=dataset_id,
            retry_token="new-token",
            reason="retry after orientation review",
            batch_api=api,
        )

    assert api.created == []
    assert json.loads(manifest_path.read_text()) == manifest


def test_failed_processor_cannot_reuse_an_earlier_retry_token(tmp_path: Path) -> None:
    """A retry token that an earlier retry used cannot start another retry."""
    dataset_id = "legacy-rgb"
    manifest_path = tmp_path / "approval.json"
    manifest = {
        "candidates": [
            {
                "asset_class": "drone_rgb_image",
                "dataset_id": dataset_id,
                "execution": {
                    "direct_odm_job_name": "map-odm-failed-again",
                    "retry_history": [{"retry_token": "used-token"}],
                    "state": "failed",
                },
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest))
    api = BatchApiDouble()
    api.states[("ihv-cenic", odm_retry_metadata_job_name(dataset_id, "used-token"))] = (
        "succeeded"
    )

    with pytest.raises(ValueError, match="token was already used"):
        direct_odm_batch_retries.retry_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=dataset_id,
            retry_token="used-token",
            reason="second processor attempt",
            batch_api=api,
        )
    assert api.created == []
    assert json.loads(manifest_path.read_text()) == manifest


def test_retry_refuses_an_entry_without_an_execution_record(tmp_path: Path) -> None:
    """Stop with the action's own error before any Job or manifest write."""

    manifest_path = tmp_path / "approval.json"
    manifest = {"candidates": [{"dataset_id": "never-run", "execution": None}]}
    manifest_path.write_text(json.dumps(manifest))
    api = BatchApiDouble()

    with pytest.raises(
        ValueError, match="direct ODM retry requires a failed entry: never-run"
    ):
        direct_odm_batch_retries.retry_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id="never-run",
            retry_token="first",
            reason="operator retry",
            batch_api=api,
        )
    assert api.created == []
    assert json.loads(manifest_path.read_text()) == manifest
