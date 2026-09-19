"""Tests for the direct ODM batch approval boundary."""

from __future__ import annotations

import pytest

from ingestion.direct_odm_batch_approval import (
    build_direct_odm_batch_approval_manifest,
)


def test_batch_approval_queues_still_images_and_excludes_video_only_m3m() -> None:
    """Only direct-ODM-compatible still images enter the approved queue."""

    manifest = build_direct_odm_batch_approval_manifest(
        _report(),
        report_uri="/reports/sorted-media-metadata-report.json",
        approved_by="operator@example.com",
        generated_at="2026-07-17T20:00:00+00:00",
    )

    assert manifest["summary"] == {
        "approved_candidate_count": 2,
        "excluded_video_only_count": 1,
        "ready_m3m_group_count": 3,
        "skipped_candidate_count": 1,
    }
    assert manifest["policy"]["dispatch_mode"] == "capacity_driven"
    assert [item["asset_class"] for item in manifest["candidates"]] == [
        "drone_multispectral",
        "drone_rgb_image",
    ]
    assert {item["execution"]["state"] for item in manifest["candidates"]} == {"queued"}
    assert manifest["excluded_sets"] == [
        {
            "asset_class": "drone_rgb_video",
            "dataset_id": "drone-rgb-video-20260717-h4-dji-video",
            "file_count": 1,
            "modality": "rgb_video",
            "path_metadata": {
                "block_id": "H4",
                "capture_date": "2026-07-17",
                "set_name": "DJI_VIDEO",
                "source": "m3m",
            },
            "reason": "video_only_not_odm_source",
            "relative_set_path": "H4/2026-07-17/m3m/DJI_VIDEO",
            "required_follow_up": "frame_extraction_policy",
            "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-07-17/m3m/DJI_VIDEO",
            "total_size": 20,
            "source_inputs": [],
        }
    ]
    assert manifest["skipped_sets"][0]["reason"] == "status_needs_review"


def _report() -> dict[str, object]:
    """Return compact M3M records spanning the direct-batch classification boundary."""

    return {
        "set_validation": {
            "sets": [
                _set("drone_multispectral", "DJI_MS", "ready"),
                _set("drone_rgb_image", "DJI_RGB", "ready"),
                _set("drone_rgb_video", "DJI_VIDEO", "ready"),
                _set("drone_multispectral", "DJI_REVIEW", "needs_review"),
                _set(
                    "derived_raster",
                    "odm_orthophoto",
                    "ready",
                    relative_suffix="/derivatives/odm/odm_orthophoto",
                ),
            ]
        }
    }


def _set(
    asset_class: str,
    set_name: str,
    status: str,
    *,
    relative_suffix: str = "",
) -> dict[str, object]:
    """Return one compact sorted M3M validation record."""

    relative = f"H4/2026-07-17/m3m/{set_name}{relative_suffix}"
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
        "status": status,
        "total_size": 20,
    }


@pytest.mark.parametrize(
    "names,duplicates",
    [
        (["DJI_A", "DJI_A"], "drone-rgb-image-20260717-h4-dji-a"),
        (
            ["DJI_B", "DJI_A", "DJI_A", "DJI_B", "DJI_A"],
            "drone-rgb-image-20260717-h4-dji-a, drone-rgb-image-20260717-h4-dji-b",
        ),
        (["DJI_A", "DJI-A"], "drone-rgb-image-20260717-h4-dji-a"),
    ],
    ids=["repeated", "sorted-unique", "normalized-collision"],
)
def test_batch_approval_reports_each_duplicate_id_once(
    names: list[str], duplicates: str
) -> None:
    """Refuse colliding source identities with one sorted list of duplicate IDs."""

    report = {
        "set_validation": {"sets": [_set("drone_rgb_image", name, "ready") for name in names]}
    }
    with pytest.raises(ValueError) as error:
        build_direct_odm_batch_approval_manifest(
            report, approved_by="operator", generated_at="2026-07-17T20:00:00+00:00"
        )
    assert str(error.value) == f"direct ODM batch has duplicate dataset IDs: {duplicates}"
