"""Tests for unsorted-intake report payload builders."""

from __future__ import annotations

from map.ingestion.s3_media_objects import S3MediaObject
from map.ingestion.unsorted_intake_report_payload import (
    build_unsorted_intake_report_payload,
    merge_unsorted_intake_report_payload,
    summarize_intake_sets,
)


def test_summarize_intake_sets_counts_status_and_asset_class() -> None:
    """Summary counts should live with the report payload owner."""

    summary = summarize_intake_sets(
        [
            _object("IHV_UPLOAD/_unsorted/M3M/A/file1.JPG", 10),
            _object("IHV_UPLOAD/_unsorted/M3M/B/file2.JPG", 20),
        ],
        [
            _set_record("M3M/A", object_count=1, total_size=10, status="ready"),
            _set_record(
                "M3M/B",
                object_count=1,
                total_size=20,
                status="needs_review",
                asset_class="ground_camera",
            ),
        ],
    )

    assert summary == {
        "object_count": 2,
        "total_size": 30,
        "set_count": 2,
        "by_sorting_status": {"needs_review": 1, "ready": 1},
        "by_asset_class": {"drone_multispectral": 1, "ground_camera": 1},
        "by_set_flag": {},
    }


def test_build_unsorted_intake_report_payload_adds_summary_and_review_queue() -> None:
    """Full and per-set report builders should share the same payload shape."""

    report = build_unsorted_intake_report_payload(
        "ihv-cenic",
        "IHV_UPLOAD/_unsorted",
        "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
        [
            _object("IHV_UPLOAD/_unsorted/M3M/set/file1.JPG", 10),
            _object("IHV_UPLOAD/_unsorted/M3M/set/file2.JPG", 20),
        ],
        [_set_record("M3M/set", object_count=2, total_size=30)],
    )

    assert report["source"] == {
        "bucket": "ihv-cenic",
        "prefix": "IHV_UPLOAD/_unsorted",
        "uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
    }
    assert report["summary"]["object_count"] == 2
    assert report["summary"]["total_size"] == 30
    assert report["summary"]["set_count"] == 1
    assert report["summary"]["by_asset_class"] == {"drone_multispectral": 1}
    assert report["summary"]["by_sorting_status"] == {"ready": 1}
    assert report["summary"]["review_queue"]["review_item_count"] == 0
    assert report["review_queue"] == []
    assert [item["relative_set_path"] for item in report["sets"]] == ["M3M/set"]


def test_merge_unsorted_intake_report_payload_dedupes_sets_by_relative_path() -> None:
    """Merged reports should keep the last set payload for each relative path."""

    report = merge_unsorted_intake_report_payload(
        "ihv-cenic",
        "IHV_UPLOAD/_unsorted",
        "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
        [
            {"sets": [_set_record("M3M/A", object_count=1, total_size=10)]},
            {"sets": [_set_record("M3M/B", object_count=2, total_size=20)]},
            {"sets": [_set_record("M3M/A", object_count=3, total_size=30)]},
        ],
    )

    assert [item["relative_set_path"] for item in report["sets"]] == ["M3M/A", "M3M/B"]
    assert report["sets"][0]["object_count"] == 3
    assert report["summary"]["object_count"] == 5
    assert report["summary"]["total_size"] == 50
    assert report["summary"]["set_count"] == 2
    assert report["summary"]["by_sorting_status"] == {"ready": 2}
    assert report["summary"]["review_queue"]["review_item_count"] == 0


def _object(key: str, size: int) -> S3MediaObject:
    """Build one S3 media object under the unsorted intake prefix."""

    return S3MediaObject(
        bucket="ihv-cenic",
        key=key,
        relative_path=key.removeprefix("IHV_UPLOAD/_unsorted/"),
        size=size,
        last_modified="2026-03-25T12:00:00+00:00",
        etag="etag",
    )


def _set_record(
    relative_set_path: str,
    *,
    object_count: int,
    total_size: int,
    status: str = "ready",
    asset_class: str = "drone_multispectral",
) -> dict[str, object]:
    """Build one intake set record, with settable counts, status, and asset class."""

    return {
        "set_id": relative_set_path.replace("/", "-"),
        "relative_set_path": relative_set_path,
        "object_count": object_count,
        "total_size": total_size,
        "sample_keys": [f"IHV_UPLOAD/_unsorted/{relative_set_path}/file.JPG"],
        "classification": {
            "asset_class": asset_class,
            "confidence": "high",
            "modality": "multispectral",
            "reasons": [],
            "source": "m3m",
        },
        "extracted_metadata": {
            "capture_date": "2026-03-25",
            "capture_date_source": "filename",
            "embedded_gps_summary": {"media_file_count": 0, "point_count": 0},
            "sidecar_gps_summary": {"point_count": 2, "sidecar_file_count": 1},
            "source": "m3m",
        },
        "sorting_candidate": {
            "block_id": "H4",
            "capture_date": "2026-03-25",
            "destination_prefix": f"IHV/SORTED/BLOCKS/H4/{relative_set_path}/",
            "destination_uri": f"s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/{relative_set_path}/",
            "reasons": [],
            "status": status,
        },
    }
