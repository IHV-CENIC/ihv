"""Direct-ODM approval, download, and processing lifecycle regressions."""

from __future__ import annotations

import json
from pathlib import Path

from tests.support.direct_odm_batch_runner_test_support import (
    BatchApiDouble,
    ready_sorted_metadata_report,
)
from ingestion.odm.direct_odm_batch_runner import advance_direct_odm_batch
from tests.support.k8s_manifest_support import pod_spec_of


def test_first_tick_persists_approval_and_submits_every_still_image(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """A capacity-driven launch submits every approved image Job with no local cap."""

    report = ready_sorted_metadata_report()
    for entry in report["set_validation"]["sets"]:
        entry.pop("workspace_mode", None)
    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(
        json.dumps(report),
        encoding="utf-8",
    )
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    api = BatchApiDouble()
    monkeypatch.setattr(
        "ingestion.odm.direct_odm_batch_transitions._public_asset_is_available",
        lambda _uri: False,
    )

    result = advance_direct_odm_batch(
        metadata_report_path=metadata_path,
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        approved_by="operator@example.com",
        create_approval=True,
        submit=True,
        store_kind="local",
        store_root=tmp_path / "catalog",
        batch_api=api,
    )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["source_report"] == str(metadata_path)
    assert result["summary"]["approved_candidate_count"] == 2
    assert result["summary"]["candidate_states"] == {"odm_download_submitted": 2}
    assert len(api.created) == 2
    assert all(job["metadata"]["name"].startswith("map-download-") for job in api.created)
    assert api.created_namespaces == ["ihv-cenic", "ihv-cenic"]
    assert manifest["summary"]["excluded_video_only_count"] == 1
    assert (tmp_path / "direct-odm-batch-latest.json").exists()


def test_workspace_upload_releases_odm_resources_before_cog_publication(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """A successful high-resource Job advances through its separate upload Job."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(
        json.dumps(_legacy_metadata_report()),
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
    metadata_result = advance_direct_odm_batch(**args)
    assert metadata_result["summary"]["candidate_states"] == {"odm_metadata_submitted": 2}
    for job in api.created:
        if job["metadata"]["name"].startswith("map-odm-metadata-"):
            api.states[("ihv-cenic", job["metadata"]["name"])] = "succeeded"
    processor_result = advance_direct_odm_batch(**args)
    assert processor_result["summary"]["candidate_states"] == {"odm_submitted": 2}
    for job in api.created:
        if job["metadata"]["name"].startswith("map-odm-"):
            api.states[("ihv-cenic", job["metadata"]["name"])] = "succeeded"
    result = advance_direct_odm_batch(**args)

    assert result["summary"]["candidate_states"] == {"workspace_upload_submitted": 2}
    workspace_uploads = [
        job for job in api.created if job["metadata"]["name"].startswith("map-upload-")
    ]
    assert len(workspace_uploads) == 2
    assert all(
        pod_spec_of(job)["containers"][0]["resources"]["requests"]["cpu"] == "1"
        for job in workspace_uploads
    )


def test_failed_source_download_surfaces_before_the_high_resource_odm_job(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """A failed copy never leaves the processor reserved or silently submitted."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(
        json.dumps(_legacy_metadata_report()),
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
        api.states[("ihv-cenic", job["metadata"]["name"])] = "failed"
    args["create_approval"] = False

    result = advance_direct_odm_batch(**args)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert result["summary"]["candidate_states"] == {"failed": 2}
    assert all(
        entry["execution"]["reason"] == "direct_odm_download_job_failed"
        for entry in manifest["candidates"]
    )
    assert all(not job["metadata"]["name"].startswith("map-odm-") for job in api.created)


def _legacy_metadata_report():
    """Keep legacy workspace transitions covered during local migration."""
    report = ready_sorted_metadata_report()
    for entry in report["set_validation"]["sets"]:
        entry["workspace_mode"] = "cephfs"
    return report
