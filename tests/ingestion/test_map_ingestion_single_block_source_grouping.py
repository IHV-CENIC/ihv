"""Tests for loose 360, phone, and glasses source/day/block grouping."""

from __future__ import annotations

from ingestion.sorting.single_block_source_grouping import group_single_block_source_sets


def test_phone_videos_and_stills_group_by_source_day_and_block() -> None:
    """Loose files share one set only when their source, day, and block all match."""

    records = [
        _record("iphone-photo", "IMG_0001.HEIC", media_kind="image", block_id="H4"),
        _record("iphone-video", "IMG_0002.MOV", media_kind="video", block_id="H4"),
        _record("iphone-other", "IMG_0003.HEIC", media_kind="image", block_id="H5"),
    ]

    grouped = group_single_block_source_sets(records)

    assert len(grouped) == 2
    by_block = {item["sorting_candidate"]["block_id"]: item for item in grouped}
    h4 = by_block["H4"]
    assert h4["relative_set_path"] == "iPhone16/2026-01-07/h4"
    assert h4["object_count"] == 2
    assert h4["classification"]["modality"] == "mixed"
    assert [item["key"] for item in h4["files"]] == [
        "IHV_UPLOAD/_unsorted/iPhone16/IMG_0001.HEIC",
        "IHV_UPLOAD/_unsorted/iPhone16/IMG_0002.MOV",
    ]
    action_group = h4["extracted_metadata"]["source_day_block_group"]
    assert action_group["source"] == "iphone"
    assert action_group["capture_date"] == "2026-01-07"
    assert action_group["block_id"] == "H4"
    assert h4["sorting_candidate"]["destination_prefix"] == (
        "IHV/SORTED/BLOCKS/H4/2026-01-07/iphone/iphone-2026-01-07-h4/"
    )
    assert by_block["H5"]["object_count"] == 1


def _record(
    set_id: str,
    filename: str,
    *,
    media_kind: str,
    block_id: str,
) -> dict[str, object]:
    """Return one independently analyzed loose iPhone media record."""

    extension = "." + filename.rsplit(".", 1)[-1].lower()
    relative_path = f"iPhone16/{filename}"
    key = f"IHV_UPLOAD/_unsorted/{relative_path}"
    return {
        "bucket": "ihv-cenic",
        "set_id": set_id,
        "set_prefix": f"IHV_UPLOAD/_unsorted/iPhone16/{filename.rsplit('.', 1)[0]}",
        "relative_set_path": relative_path.rsplit(".", 1)[0],
        "object_count": 1,
        "total_size": 10,
        "latest_modified": "2026-01-07T12:00:00+00:00",
        "classification": {
            "asset_class": "drone_rgb_video" if media_kind == "video" else "drone_rgb_image",
            "modality": "video" if media_kind == "video" else "rgb",
            "confidence": "high",
            "reasons": [],
        },
        "extracted_metadata": {
            "source": "iphone",
            "capture_date": "2026-01-07",
            "spatial_assignment": {
                "assignment_confidence": "high",
                "assignment_method": "gps_polygon_intersection",
                "block_counts": {block_id: 1},
                "block_id": block_id,
                "point_count": 1,
                "suggested_block_id": block_id,
                "unmatched_point_count": 0,
                "reasons": [],
            },
        },
        "sorting_candidate": {
            "status": "ready",
            "destination_prefix": (
                f"IHV/SORTED/BLOCKS/{block_id}/2026-01-07/iphone/{set_id}/"
            ),
            "block_id": block_id,
            "capture_date": "2026-01-07",
            "source": "iphone",
            "set_name": set_id,
            "reasons": [],
        },
        "files": [
            {
                "key": key,
                "extension": extension,
                "role": "media",
                "media_kind": media_kind,
                "size": 10,
                "extraction_requirements": [],
                "filename_metadata": {
                    "date_token": "20260107",
                    "time_token": "120000",
                },
            }
        ],
    }
