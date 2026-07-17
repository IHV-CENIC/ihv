"""Tests for capacity-driven direct ODM batch state advancement."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import map.ingestion.direct_odm_batch_runner as direct_odm_batch_runner
from map.ingestion.direct_odm_batch_runner import advance_direct_odm_batch


class _BatchApi:
    """Record Jobs submitted by the batch runner without contacting Kubernetes."""

    def __init__(self) -> None:
        self.created: list[dict[str, Any]] = []

    def create_namespaced_job(self, *, namespace: str, body: dict[str, Any]) -> None:
        assert namespace == "scaleodm"
        self.created.append(body)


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
        "map.ingestion.direct_odm_batch_runner._public_asset_is_available",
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
    assert result["summary"]["candidate_states"] == {"odm_submitted": 2}
    assert len(api.created) == 2
    assert all(job["metadata"]["name"].startswith("map-odm-") for job in api.created)
    assert manifest["summary"]["excluded_video_only_count"] == 1
    assert (tmp_path / "direct-odm-batch-latest.json").exists()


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

    monkeypatch.setattr(direct_odm_batch_runner, "urlopen", fake_urlopen)
    monkeypatch.setattr(
        direct_odm_batch_runner,
        "_public_cog_spatial_metadata",
        lambda _uri: {"bbox": [-1, -2, 3, 4], "footprint": {"type": "Polygon"}},
    )

    evidence = direct_odm_batch_runner._verify_published_cog(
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
        "set_prefix": f"IHV_UPLOAD/_sorted_data/BLOCKS/{relative}",
        "status": "ready",
        "total_size": 20,
    }
