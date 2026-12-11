"""Sorted-media report fanout discovery, per-set build, and wrapper regressions."""

from __future__ import annotations

from pathlib import Path

from ingestion.sorting.sorted_metadata_report_fanout import (
    build_sorted_media_metadata_report_for_set,
    discover_sorted_media_metadata_sets,
    merge_sorted_media_metadata_reports,
)
from ingestion.media.media_set_record_options import MediaInspectionReaders
from ingestion.sorting.sorted_metadata_report_options import MetadataReportOptions


def test_sorted_media_metadata_report_supports_per_set_split_and_merge() -> None:
    """Parallel sorted runs can discover sets, build partials, and merge the final report."""

    sorted_prefix = "IHV/SORTED/BLOCKS"
    keys = [
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.JPG",
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/DJI_20260325150238_0001_D.SRT",
        f"{sorted_prefix}/H5/2026-03-26/i360/Camera01/VID_20260326_120000_00_001.insv",
    ]
    listed_prefixes: list[str] = []

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        listed_prefixes.append(prefix)
        return [
            {"Key": key, "Size": index + 10, "ETag": f'"etag-{index}"'}
            for index, key in enumerate(keys)
            if key.startswith(prefix)
        ]

    options = MetadataReportOptions()
    set_paths = discover_sorted_media_metadata_sets(options, object_lister=fake_lister)
    h4_report = build_sorted_media_metadata_report_for_set(
        "H4/2026-03-25/m3m/DJI_001",
        options,
        object_lister=fake_lister,
        readers=MediaInspectionReaders(sidecar_loader=lambda *_: None),
    )
    h5_report = build_sorted_media_metadata_report_for_set(
        "H5/2026-03-26/i360/Camera01",
        options,
        object_lister=fake_lister,
    )
    merged = merge_sorted_media_metadata_reports([h5_report, h4_report], options)

    assert set_paths == [
        "H4/2026-03-25/m3m/DJI_001",
        "H5/2026-03-26/i360/Camera01",
    ]
    assert listed_prefixes == [
        sorted_prefix,
        f"{sorted_prefix}/H4/2026-03-25/m3m/DJI_001/",
        f"{sorted_prefix}/H5/2026-03-26/i360/Camera01/",
    ]
    assert [item["key"] for item in h4_report["files"]] == keys[:2]
    assert [item["key"] for item in h5_report["files"]] == keys[2:]
    assert merged["summary"]["file_count"] == 3
    assert merged["summary"]["set_validation"]["set_count"] == 2
    assert [item["key"] for item in merged["files"]] == keys
    assert [
        item["relative_set_path"] for item in merged["set_validation"]["sets"]
    ] == set_paths


def test_sorted_media_metadata_report_for_set_filters_recursive_child_prefixes() -> None:
    """A set pod should not reprocess files owned by child set prefixes."""

    sorted_prefix = "IHV/SORTED/BLOCKS"
    direct_key = f"{sorted_prefix}/Cd/2025-12-17/m3m/DJI_0001.JPG"
    child_key = f"{sorted_prefix}/Cd/2025-12-17/m3m/images/DJI_0002.JPG"

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": key, "Size": index + 10, "ETag": f'"etag-{index}"'}
            for index, key in enumerate([direct_key, child_key])
            if key.startswith(prefix)
        ]

    parent_report = build_sorted_media_metadata_report_for_set(
        "Cd/2025-12-17/m3m",
        MetadataReportOptions(),
        object_lister=fake_lister,
    )
    child_report = build_sorted_media_metadata_report_for_set(
        "Cd/2025-12-17/m3m/images",
        MetadataReportOptions(),
        object_lister=fake_lister,
    )
    merged = merge_sorted_media_metadata_reports(
        [parent_report, child_report],
        MetadataReportOptions(),
    )

    assert [item["key"] for item in parent_report["files"]] == [direct_key]
    assert [item["key"] for item in child_report["files"]] == [child_key]
    assert [item["key"] for item in merged["files"]] == [direct_key, child_key]


def test_merge_sorted_media_metadata_reports_deduplicates_overlapping_partials() -> None:
    """Overlapping split reports should publish unique files and set rows."""

    sorted_prefix = "IHV/SORTED/BLOCKS"
    file_key = f"{sorted_prefix}/H4/2026-01-07/m3m/images/DJI_0001.JPG"
    set_path = "H4/2026-01-07/m3m/images"
    partial_report = {
        "files": [
            {
                "key": file_key,
                "extension": ".jpg",
                "role": "media",
                "media_kind": "image",
                "size": 10,
            }
        ],
        "set_validation": {
            "sets": [
                {
                    "relative_set_path": set_path,
                    "status": "needs_review",
                    "findings": [
                        {
                            "category": "spatial_discrepancy",
                            "priority": "medium",
                            "message": (
                                "sorted path block H4 differs from GPS-suggested block H5"
                            ),
                        }
                    ],
                }
            ]
        },
    }

    merged = merge_sorted_media_metadata_reports(
        [partial_report, partial_report],
        MetadataReportOptions(),
    )

    assert merged["summary"]["file_count"] == 1
    assert merged["summary"]["set_validation"]["set_count"] == 1
    assert merged["summary"]["set_validation"]["review_needed_set_count"] == 1
    assert merged["summary"]["set_validation"]["by_finding_category"] == {
        "spatial_discrepancy": 1
    }
    assert [item["key"] for item in merged["files"]] == [file_key]
    assert [item["relative_set_path"] for item in merged["set_validation"]["sets"]] == [
        set_path
    ]


def test_merge_sorted_media_metadata_reports_groups_daily_i360_sets() -> None:
    """The sorted merger builds one I360 set per source, day, and block."""

    first_path = "H4/2026-01-07/i360/20260107_120100_022"
    second_path = "H4/2026-01-07/i360/20260107_120200_023"
    first = _ready_i360_partial(first_path, "VID_20260107_120100_00_022.insv")
    second = _ready_i360_partial(second_path, "VID_20260107_120200_00_023.insv")

    merged = merge_sorted_media_metadata_reports(
        [first, second],
        MetadataReportOptions(),
    )

    sets = merged["set_validation"]["sets"]
    assert [item["relative_set_path"] for item in sets] == [
        "H4/2026-01-07/i360/i360-2026-01-07-h4"
    ]
    action_group = sets[0]["extracted_metadata"]["i360_action_group"]
    assert action_group["grouped_for"] == "sorted_validation_and_actions"
    assert action_group["group_kind"] == "single_block_source_day"
    assert action_group["member_relative_set_paths"] == [first_path, second_path]
    assert {item["relative_parent"] for item in merged["files"]} == {
        sets[0]["relative_set_path"]
    }
    merge_source = Path("ingestion/sorting/sorted_metadata_report_merge.py").read_text(
        encoding="utf-8"
    )
    grouping_source = Path("ingestion/sorting/single_block_source_grouping.py").read_text(
        encoding="utf-8"
    )
    assert "def _group_adjacent_i360_validation_sets" not in merge_source
    assert "_group_sorted_single_block_source_sets" in merge_source
    assert "def group_sorted_single_block_source_sets" in grouping_source
    assert "sorted_single_block_source_grouping" not in merge_source


def _ready_i360_partial(relative_set_path: str, filename: str) -> dict[str, object]:
    """Return one ready I360 per-set payload like a parallel extraction output."""

    return {
        "files": [
            {
                "extension": ".insv",
                "key": f"IHV/SORTED/BLOCKS/{relative_set_path}/{filename}",
                "media_kind": "video",
                "path_metadata": {
                    "block_id": "H4",
                    "capture_date": "2026-01-07",
                    "source": "i360",
                    "set_name": relative_set_path.rsplit("/", 1)[-1],
                },
                "relative_parent": relative_set_path,
                "role": "media",
                "size": 10,
            }
        ],
        "set_validation": {
            "sets": [
                {
                    "asset_class": "i360_row_video",
                    "by_role": {"media": 1},
                    "extracted_metadata": {
                        "spatial_assignment": {
                            "assignment_method": "i360_majority_gps_polygon_intersection",
                            "block_counts": {"H4": 2, "H5": 1},
                            "block_id": "H4",
                            "point_count": 3,
                        }
                    },
                    "file_count": 1,
                    "findings": [],
                    "path_metadata": {
                        "block_id": "H4",
                        "capture_date": "2026-01-07",
                        "source": "i360",
                        "set_name": relative_set_path.rsplit("/", 1)[-1],
                    },
                    "relative_set_path": relative_set_path,
                    "status": "ready",
                    "total_size": 10,
                }
            ]
        },
    }
