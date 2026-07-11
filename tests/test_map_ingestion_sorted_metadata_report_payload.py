"""Tests for sorted-media metadata-report merge and payload helpers."""

from __future__ import annotations

from map.ingestion import sorted_embedded_gps_payload
from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report_for_set,
    discover_sorted_media_metadata_sets,
    merge_sorted_media_metadata_reports,
)
from map.ingestion.sorted_metadata_report_payload import (
    merge_sorted_metadata_report_payloads,
)


def test_sorted_media_metadata_report_supports_per_set_split_and_merge() -> None:
    """Parallel sorted runs can discover sets, build partials, and merge the final report."""

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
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

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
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

    sorted_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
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
                                "sorted path block H4 differs from "
                                "GPS-suggested block H5"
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
    assert [
        item["relative_set_path"] for item in merged["set_validation"]["sets"]
    ] == [set_path]


def test_merge_sorted_media_metadata_reports_suppresses_split_for_sibling_sets() -> None:
    """Sorted sibling sets should not become split-block review rows."""

    partial_reports = [
        _split_sibling_partial("H4", "H5"),
        _split_sibling_partial("H5", "H4"),
    ]

    merged = merge_sorted_metadata_report_payloads(
        partial_reports,
        bucket="ihv-cenic",
        sorted_prefix="prefix",
        uri="s3://ihv-cenic/prefix/",
    )

    validation = merged["set_validation"]
    assert validation["review_needed_set_count"] == 0
    assert validation["by_finding_category"] == {}
    assert [item["status"] for item in validation["sets"]] == ["ready", "ready"]
    assert [item["findings"] for item in validation["sets"]] == [[], []]


def test_merge_sorted_media_metadata_reports_keeps_uncovered_split_blocks() -> None:
    """Do not hide a split finding unless sibling sets cover every candidate block."""

    partial_reports = [_split_sibling_partial("H4", "H5", extra_blocks=["H6"])]

    merged = merge_sorted_metadata_report_payloads(
        partial_reports,
        bucket="ihv-cenic",
        sorted_prefix="prefix",
        uri="s3://ihv-cenic/prefix/",
    )

    validation = merged["set_validation"]
    assert validation["review_needed_set_count"] == 1
    assert validation["by_finding_category"] == {"split_candidate": 1}
    assert validation["sets"][0]["status"] == "needs_review"


def test_sorted_metadata_report_payload_merge_sorts_and_summarizes_partials() -> None:
    """The payload owner should merge partial files and validation counts directly."""

    partial_reports = [
        {
            "files": [
                {
                    "key": "prefix/b.JPG",
                    "extension": ".jpg",
                    "role": "media",
                    "media_kind": "image",
                    "size": 20,
                    "sidecar_keys": ["prefix/b.SRT"],
                },
                {
                    "key": "prefix/a.JPG",
                    "extension": ".jpg",
                    "role": "media",
                    "media_kind": "image",
                    "size": 10,
                },
            ],
            "set_validation": {
                "sets": [
                    {
                        "relative_set_path": "H5/2026-03-26/m3m",
                        "status": "needs_review",
                        "findings": [
                            {"category": "spatial_discrepancy", "priority": "high"}
                        ],
                    }
                ]
            },
        }
    ]

    merged = merge_sorted_metadata_report_payloads(
        partial_reports,
        bucket="ihv-cenic",
        sorted_prefix="prefix",
        uri="s3://ihv-cenic/prefix/",
    )

    assert merged["source"] == {
        "bucket": "ihv-cenic",
        "prefix": "prefix",
        "uri": "s3://ihv-cenic/prefix/",
    }
    assert [item["key"] for item in merged["files"]] == ["prefix/a.JPG", "prefix/b.JPG"]
    assert merged["summary"]["total_size"] == 30
    assert merged["summary"]["media_sidecar_link_count"] == 1
    assert merged["summary"]["set_validation"]["by_finding_category"] == {
        "spatial_discrepancy": 1
    }


def _split_sibling_partial(
    path_block: str,
    sibling_block: str,
    *,
    extra_blocks: list[str] | None = None,
) -> dict[str, object]:
    relative_set_path = f"{path_block}/2026-01-08/m3m/DJI_202601081557_002"
    split_blocks = sorted({path_block, sibling_block, *(extra_blocks or [])})
    return {
        "files": [
            {
                "extension": ".jpg",
                "key": f"prefix/{relative_set_path}/DJI_0001.JPG",
                "media_kind": "image",
                "role": "media",
                "size": 10,
            }
        ],
        "set_validation": {
            "sets": [
                {
                    "relative_set_path": relative_set_path,
                    "status": "needs_review",
                    "path_metadata": {
                        "block_id": path_block,
                        "capture_date": "2026-01-08",
                        "source": "m3m",
                        "set_name": "DJI_202601081557_002",
                    },
                    "extracted_metadata": {
                        "split_candidate": {
                            "blocks": split_blocks,
                            "candidate": True,
                        }
                    },
                    "findings": [
                        {
                            "category": "split_candidate",
                            "message": "ordered GPS evidence forms 2 sections",
                            "priority": "medium",
                        }
                    ],
                }
            ]
        },
    }


def test_sorted_embedded_gps_payload_does_not_reexport_gps_helpers() -> None:
    """The payload module should expose payload builders, not shared GPS helpers."""

    assert "VIDEO_EXTENSIONS" not in sorted_embedded_gps_payload.__dict__
    assert "embedded_gps_summary" not in sorted_embedded_gps_payload.__dict__
    assert "media_supports_embedded_gps" not in sorted_embedded_gps_payload.__dict__
    assert "normalize_embedded_gps_result" not in sorted_embedded_gps_payload.__dict__
    assert set(sorted_embedded_gps_payload.__all__) == {
        "attach_sorted_embedded_gps_metadata",
        "build_skipped_sorted_embedded_gps_metadata",
        "build_sorted_embedded_gps_metadata_from_points",
        "mark_sorted_embedded_gps_skipped_for_sidecars",
    }
