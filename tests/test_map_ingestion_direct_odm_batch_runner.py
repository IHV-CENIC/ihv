"""Tests for capacity-driven direct ODM batch state advancement."""

from __future__ import annotations

import json
from pathlib import Path
from threading import Barrier, Thread
from typing import Any

import pytest

import map.ingestion.direct_odm_batch_documents as direct_odm_batch_documents
import map.ingestion.direct_odm_batch_entry as direct_odm_batch_entry
import map.ingestion.direct_odm_batch_kubernetes as direct_odm_batch_kubernetes
import map.ingestion.direct_odm_batch_publication as direct_odm_batch_publication
import map.ingestion.direct_odm_batch_retries as direct_odm_batch_retries
import map.ingestion.direct_odm_batch_runner as direct_odm_batch_runner
from map.ingestion.direct_odm_batch_jobs import (
    DIRECT_ODM_JOB_NAMESPACE,
)
from map.ingestion.direct_odm_batch_runner import (
    advance_direct_odm_batch,
)


class _ApiError(Exception):
    """Minimal Kubernetes-style error with a status code."""

    def __init__(self, status: int) -> None:
        self.status = status


class _BatchApi:
    """Record Jobs submitted by the batch runner without contacting Kubernetes."""

    def __init__(self) -> None:
        self.created: list[dict[str, Any]] = []
        self.created_namespaces: list[str] = []
        self.deleted: list[tuple[str, str]] = []
        self.states: dict[tuple[str, str], str] = {}

    def create_namespaced_job(self, *, namespace: str, body: dict[str, Any]) -> None:
        assert namespace == "ihv-cenic"
        self.created.append(body)
        self.created_namespaces.append(namespace)

    def read_namespaced_job(self, *, name: str, namespace: str) -> dict[str, object]:
        state = self.states.get((namespace, name))
        if state is None:
            raise _ApiError(404)
        if state == "succeeded":
            return {"status": {"succeeded": 1}}
        if state == "failed":
            return {"status": {"failed": 1}}
        return {"status": {"active": 1}}

    def delete_namespaced_job(
        self, *, name: str, namespace: str, propagation_policy: str
    ) -> None:
        assert namespace == "ihv-cenic"
        assert propagation_policy == "Background"
        self.deleted.append((namespace, name))
        self.states.pop((namespace, name), None)


class _Response:
    """Minimal URL response object for range and TiTiler inspection tests."""

    def __init__(self, status: int, headers: dict[str, str], body: bytes) -> None:
        self.status = status
        self.headers = headers
        self._body = body

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self, _size: int | None = None) -> bytes:
        return self._body


def test_first_tick_persists_approval_and_submits_every_still_image(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """A capacity-driven launch submits every approved image Job with no local cap."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(json.dumps(_report()), encoding="utf-8")
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    api = _BatchApi()
    monkeypatch.setattr(
        "map.ingestion.direct_odm_batch_entry._public_asset_is_available",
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


def test_atomic_report_writes_do_not_share_a_temporary_file(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Overlapping Dagster ticks can publish the same report without a replace race."""

    report_path = tmp_path / "direct-odm-batch" / "shared-plan.json"
    write_barrier = Barrier(2)
    original_write_json = direct_odm_batch_documents.write_json

    def synchronized_write_json(*args: Any, **kwargs: Any) -> None:
        original_write_json(*args, **kwargs)
        write_barrier.wait(timeout=5)

    monkeypatch.setattr(direct_odm_batch_documents, "write_json", synchronized_write_json)
    errors: list[Exception] = []

    def write_report(payload: dict[str, str]) -> None:
        try:
            direct_odm_batch_documents.write_object(report_path, payload)
        except Exception as exc:  # Keep both thread failures visible to the assertion.
            errors.append(exc)

    writers = [
        Thread(target=write_report, args=({"writer": writer},))
        for writer in ("first", "second")
    ]
    for writer in writers:
        writer.start()
    for writer in writers:
        writer.join(timeout=10)

    assert all(not writer.is_alive() for writer in writers)
    assert errors == []
    assert json.loads(report_path.read_text(encoding="utf-8"))["writer"] in {
        "first",
        "second",
    }
    assert list(report_path.parent.glob(f".{report_path.name}.*.tmp")) == []


def test_workspace_upload_releases_odm_resources_before_cog_publication(
    tmp_path: Path, monkeypatch
) -> None:
    """A successful high-resource Job advances through its separate upload Job."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(json.dumps(_report()), encoding="utf-8")
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    api = _BatchApi()
    monkeypatch.setattr(
        "map.ingestion.direct_odm_batch_entry._public_asset_is_available",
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
        job["spec"]["template"]["spec"]["containers"][0]["resources"]["requests"]["cpu"] == "1"
        for job in workspace_uploads
    )


def test_failed_source_download_surfaces_before_the_high_resource_odm_job(
    tmp_path: Path, monkeypatch
) -> None:
    """A failed copy never leaves the processor reserved or silently submitted."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(json.dumps(_report()), encoding="utf-8")
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    api = _BatchApi()
    monkeypatch.setattr(
        "map.ingestion.direct_odm_batch_entry._public_asset_is_available",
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


def test_failed_cog_jobs_are_deleted_and_resubmitted_with_a_bounded_retry(
    tmp_path: Path, monkeypatch
) -> None:
    """A failed publication Job advances through a durable replacement state."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(json.dumps(_report()), encoding="utf-8")
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    api = _BatchApi()
    monkeypatch.setattr(
        "map.ingestion.direct_odm_batch_entry._public_asset_is_available",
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
    tmp_path: Path, monkeypatch
) -> None:
    """A failed low-resource workspace upload cannot strand a completed ODM run."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(json.dumps(_report()), encoding="utf-8")
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    api = _BatchApi()
    monkeypatch.setattr(
        "map.ingestion.direct_odm_batch_entry._public_asset_is_available",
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
    tmp_path: Path, monkeypatch
) -> None:
    """Publication retries surface an actionable terminal state instead of looping forever."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(json.dumps(_report()), encoding="utf-8")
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
                            "cog_job_name": "map-cog-drone-multispectral-20260717-h4-dji-ms",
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
    api = _BatchApi()
    api.states[("ihv-cenic", "map-cog-drone-multispectral-20260717-h4-dji-ms")] = "failed"
    monkeypatch.setattr(
        "map.ingestion.direct_odm_batch_entry._public_asset_is_available",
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
    tmp_path: Path, monkeypatch
) -> None:
    """A removed COG Job cannot leave its approved entry permanently submitted."""

    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(json.dumps(_report()), encoding="utf-8")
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
                            "cog_job_name": "map-cog-drone-multispectral-20260717-h4-dji-ms",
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
        "map.ingestion.direct_odm_batch_entry._public_asset_is_available",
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
        batch_api=_BatchApi(),
    )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert result["summary"]["candidate_states"] == {"cog_retry_queued": 1}
    execution = manifest["candidates"][0]["execution"]
    assert execution["reason"] == "fullres_cog_job_missing"
    assert execution["publication_retry_attempts"] == {"cog": 1}


def test_publication_retry_rejects_unknown_state_before_rendering_a_job() -> None:
    """A malformed manifest state must not silently create a COG replacement Job."""

    api = _BatchApi()

    with pytest.raises(ValueError, match="unsupported direct-ODM publication retry state"):
        direct_odm_batch_publication.resume_publication_retry(
            {"dataset_id": "invalid-retry-state"},
            {},
            {},
            batch_id="invalid-retry-state",
            submit=False,
            batch_api=api,
            state="unexpected_retry_state",
        )

    assert api.created == []
    assert api.deleted == []


def test_direct_odm_runner_keeps_one_canonical_namespace_owner() -> None:
    """Transport owns namespace fallback without restoring the runner helper surface."""

    source = Path(direct_odm_batch_runner.__file__).read_text(encoding="utf-8")
    transport_source = Path(direct_odm_batch_kubernetes.__file__).read_text(encoding="utf-8")

    assert (
        direct_odm_batch_kubernetes.job_namespace({}, "direct_odm_job_namespace")
        == DIRECT_ODM_JOB_NAMESPACE
    )
    assert not hasattr(direct_odm_batch_runner, "_job_namespace")
    assert "def job_namespace" in transport_source
    assert "scale" + "odm" not in source.lower()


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
                        "set_prefix": ("IHV/SORTED/BLOCKS/H4/2025-12-16/m3m/DJI_MS"),
                        "execution": {
                            "direct_odm_job_name": "map-odm-original-failure",
                            "direct_odm_job_namespace": "ihv-cenic",
                            "reason": "direct_odm_job_failed",
                            "state": "failed",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    api = _BatchApi()
    api.states[("ihv-cenic", "map-odm-original-failure")] = "failed"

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
    assert retry["spec"]["template"]["spec"]["containers"][0]["image"] == (
        "docker.io/opendronemap/odm:3.5.6"
    )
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


def test_published_cog_verification_preserves_range_spatial_and_titiler_evidence(
    monkeypatch,
) -> None:
    """Completed entries retain the required public verification evidence."""

    requests: list[Any] = []

    def fake_urlopen(request: Any, timeout: int) -> _Response:
        assert timeout == 60
        requests.append(request)
        if "/cog/info?" in request.full_url:
            return _Response(200, {}, b'{"width": 123, "height": 45}')
        return _Response(206, {"Content-Range": "bytes 0-16383/99999"}, b"II*")

    monkeypatch.setattr(direct_odm_batch_publication, "urlopen", fake_urlopen)
    monkeypatch.setattr(
        direct_odm_batch_publication,
        "_public_cog_spatial_metadata",
        lambda _uri: {"bbox": [-1, -2, 3, 4], "footprint": {"type": "Polygon"}},
    )

    evidence = direct_odm_batch_publication.verify_published_cog(
        "https://example.invalid/orthomosaic.tif",
        "https://titiler.invalid",
    )

    assert requests[0].get_header("Range") == "bytes=0-16383"
    assert evidence == {
        "public_asset_uri": "https://example.invalid/orthomosaic.tif",
        "range_read": {
            "bytes_read": 3,
            "content_range": "bytes 0-16383/99999",
            "http_status": 206,
            "ok": True,
        },
        "spatial_metadata": {
            "bbox": [-1, -2, 3, 4],
            "footprint": {"type": "Polygon"},
        },
        "status": "verified",
        "titiler_info": {"height": 45, "width": 123},
    }


def test_direct_odm_runner_keeps_manifest_and_entry_state_surfaces_direct() -> None:
    """Keep manifest lifecycle, entry state, publication, and transport in direct owners."""

    runner_source = Path(direct_odm_batch_runner.__file__).read_text(encoding="utf-8")
    entry_source = Path(direct_odm_batch_entry.__file__).read_text(encoding="utf-8")
    publication_source = Path(direct_odm_batch_publication.__file__).read_text(
        encoding="utf-8"
    )
    transport_source = Path(direct_odm_batch_kubernetes.__file__).read_text(encoding="utf-8")
    retry_script_source = (
        Path(__file__).resolve().parents[1] / "scripts" / "retry_direct_odm_batch.py"
    ).read_text(encoding="utf-8")

    assert not hasattr(direct_odm_batch_runner, "_verify_published_cog")
    assert not hasattr(direct_odm_batch_runner, "_job_state")
    assert not hasattr(direct_odm_batch_runner, "_advance_entry")
    assert not hasattr(direct_odm_batch_runner, "retry_failed_direct_odm_entry")
    assert "def _verify_published_cog" not in runner_source
    assert "def _job_state" not in runner_source
    assert "def _advance_entry" not in runner_source
    assert "urlopen" not in runner_source
    assert direct_odm_batch_entry.__all__ == [
        "DirectOdmBatchEntryContext",
        "advance_direct_odm_batch_entry",
    ]
    assert "def advance_direct_odm_batch_entry" in entry_source
    assert "def verify_published_cog" in publication_source
    assert "def job_state" in transport_source
    assert "from map.ingestion.direct_odm_batch_retries import" in retry_script_source


def _report() -> dict[str, object]:
    """Return ready M3M records spanning still imagery and video-only input."""

    return {
        "source": {"bucket": "ihv-cenic"},
        "set_validation": {
            "sets": [
                _set("drone_multispectral", "DJI_MS"),
                _set("drone_rgb_image", "DJI_RGB"),
                _set("drone_rgb_video", "DJI_VIDEO"),
            ]
        },
    }


def _set(asset_class: str, set_name: str) -> dict[str, object]:
    """Return one ready M3M set record."""

    relative = f"H4/2026-07-17/m3m/{set_name}"
    return {
        "asset_class": asset_class,
        "file_count": 1,
        "modality": asset_class.removeprefix("drone_"),
        "path_metadata": {
            "block_id": "H4",
            "capture_date": "2026-07-17",
            "set_name": set_name,
            "source": "m3m",
        },
        "relative_set_path": relative,
        "set_prefix": f"IHV/SORTED/BLOCKS/{relative}",
        "status": "ready",
        "total_size": 20,
    }
