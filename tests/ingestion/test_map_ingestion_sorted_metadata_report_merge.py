"""Direct sorted-media report reconciliation and payload-merge regressions."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingestion.sorting.sorted_metadata_report_fanout import merge_sorted_media_metadata_reports

from ingestion.sorting.sorted_metadata_report_merge import (
    merge_sorted_metadata_report_payloads,
)


def _combination_partial(
    relative_set_path: str,
    marker_name: str,
    candidate: dict[str, object],
) -> dict[str, object]:
    """Return one minimal sorted partial with a physical combination marker."""

    return {
        "files": [
            {
                "extension": ".txt",
                "file_name": marker_name,
                "key": f"prefix/{relative_set_path}/{marker_name}",
                "media_kind": "other",
                "relative_parent": relative_set_path,
                "relative_path": f"{relative_set_path}/{marker_name}",
                "role": "sidecar",
                "size": 10,
            }
        ],
        "set_validation": {
            "sets": [
                {
                    "relative_set_path": relative_set_path,
                    "status": "ready",
                    "findings": [],
                    "path_metadata": {"block_id": "Ce"},
                    "extracted_metadata": {"combination_candidates": [candidate]},
                }
            ]
        },
    }


def _split_sibling_partial(
    path_block: str,
    sibling_block: str,
    *,
    extra_blocks: list[str] | None = None,
) -> dict[str, object]:
    """Return one split-candidate partial with its physical lineage marker."""

    relative_set_path = f"{path_block}/2026-01-08/m3m/DJI_202601081557_002"
    split_blocks = sorted({path_block, sibling_block, *(extra_blocks or [])})
    return {
        "files": [
            {
                "extension": ".jpg",
                "key": f"prefix/{relative_set_path}/DJI_0001.JPG",
                "relative_parent": relative_set_path,
                "relative_path": f"{relative_set_path}/DJI_0001.JPG",
                "file_name": "DJI_0001.JPG",
                "media_kind": "image",
                "role": "media",
                "size": 10,
                "etag": f"etag-{path_block}",
            },
            {
                "extension": ".txt",
                "key": f"prefix/{relative_set_path}/_SPLIT SET - from set original_.txt",
                "relative_parent": relative_set_path,
                "relative_path": (f"{relative_set_path}/_SPLIT SET - from set original_.txt"),
                "file_name": "_SPLIT SET - from set original_.txt",
                "media_kind": "other",
                "role": "sidecar",
                "size": 10,
                "etag": f"marker-{path_block}",
            },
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


def test_merge_sorted_media_metadata_reports_suppresses_split_for_sibling_sets() -> None:
    """Do not retain split-block review rows when sorted siblings cover them."""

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


def test_merge_sorted_media_metadata_reports_accepts_reciprocal_combo_markers() -> None:
    """Clear combination review findings when reciprocal continuation markers exist."""

    first = "Ce/2025-12-16/m3m/DJI_005"
    second = "Ce/2025-12-16/m3m/DJI_006"
    marker_plans = [
        {
            "file_name": "_COMBINED SET - continues Ce__DJI_006_.txt",
            "relative_set_path": first,
            "relation_type": "combination",
        },
        {
            "file_name": "_COMBINED SET - continues Ce__DJI_005_.txt",
            "relative_set_path": second,
            "relation_type": "combination",
        },
    ]
    candidate = {
        "block_id": "Ce",
        "member_relative_set_paths": [first, second],
        "lineage_marker_plans": marker_plans,
    }
    partials = [
        _combination_partial(first, marker_plans[0]["file_name"], candidate),
        _combination_partial(second, marker_plans[1]["file_name"], candidate),
    ]

    merged = merge_sorted_metadata_report_payloads(
        partials,
        bucket="ihv-cenic",
        sorted_prefix="prefix",
        uri="s3://ihv-cenic/prefix/",
    )

    validation = merged["set_validation"]
    assert validation["review_needed_set_count"] == 0
    assert validation["by_finding_category"] == {}
    for record in validation["sets"]:
        assert record["status"] == "ready"
        tracking = record["extracted_metadata"]["combination_candidates"][0][
            "lineage_tracking"
        ]
        assert tracking == {
            "classification": "tracked_combination",
            "expected_marker_count": 2,
            "present_marker_count": 2,
            "missing_markers": [],
        }
    merge_source = Path("ingestion/sorting/sorted_metadata_report_merge.py").read_text(
        encoding="utf-8"
    )
    assert "from ingestion.media.metadata_set_validation_findings import" in merge_source
    assert "relation_findings as _relation_findings" not in merge_source


def test_sorted_metadata_report_payload_merge_sorts_and_summarizes_partials() -> None:
    """Merge partial files and validation counts through the direct payload owner."""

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
                        "findings": [{"category": "spatial_discrepancy", "priority": "high"}],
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


def test_sorted_merge_uses_file_capture_windows_for_route_continuations() -> None:
    """Use capture end-to-start gaps instead of timestamped set-folder start gaps."""

    first = _route_continuation_partial(
        "H3/2026-05-27/m3m/DJI_202605271300_001",
        file_times=["130000", "133000"],
        average_altitude_m=98.5,
    )
    second = _route_continuation_partial(
        "P2/2026-05-27/m3m/DJI_202605271345_002",
        file_times=["134500", "140000"],
        average_altitude_m=105.0,
    )

    merged = merge_sorted_metadata_report_payloads(
        [first, second],
        bucket="ihv-cenic",
        sorted_prefix="prefix",
        uri="s3://ihv-cenic/prefix/",
    )

    sets = merged["set_validation"]["sets"]
    candidate = sets[0]["extracted_metadata"]["route_continuation_candidates"][0]
    assert candidate["max_gap_seconds"] == 900.0
    assert candidate["confidence"] == "high"
    assert all("files" not in record for record in sets)


def _route_continuation_partial(
    relative_set_path: str,
    *,
    file_times: list[str],
    average_altitude_m: float,
) -> dict[str, object]:
    """Return one sorted partial with dominant-route and file-timestamp evidence."""

    route_id = "Big 2/Still boundary"
    files = [
        {
            "key": f"prefix/{relative_set_path}/capture-{time_token}.tif",
            "relative_parent": relative_set_path,
            "relative_path": f"{relative_set_path}/capture-{time_token}.tif",
            "file_name": f"capture-{time_token}.tif",
            "extension": ".tif",
            "media_kind": "raster",
            "role": "media",
            "size": 10,
            "filename_metadata": {
                "date_token": "20260527",
                "time_token": time_token,
            },
        }
        for time_token in file_times
    ]
    return {
        "files": files,
        "set_validation": {
            "sets": [
                {
                    "relative_set_path": relative_set_path,
                    "classification": {"asset_class": "drone_multispectral"},
                    "path_metadata": {
                        "capture_date": "2026-05-27",
                        "source": "m3m",
                    },
                    "extracted_metadata": {
                        "altitude_summary": {
                            "altitude_reference": "ellipsoid",
                            "average_altitude_m": average_altitude_m,
                        },
                        "spatial_assignment": {
                            "point_count": 100,
                            "route_boundary_counts": {route_id: 100},
                            "boundary_fit": {
                                "contained_field_blocks": [],
                                "field_blocks": [],
                                "ugcs_route_boundaries": [
                                    {
                                        "route_boundary_id": route_id,
                                        "sample_count": 4,
                                        "covered_sample_count": 2,
                                        "covered_sample_indexes": [0, 1],
                                        "coverage_percent": 50.0,
                                    }
                                ],
                            },
                        },
                    },
                    "sorting_candidate": {
                        "capture_date": "2026-05-27",
                        "source": "m3m",
                        "status": "ready",
                        "reasons": [],
                    },
                    "findings": [],
                    "status": "ready",
                }
            ]
        },
    }


def test_sorted_report_keeps_sets_from_one_shot_partial_iterables() -> None:
    """Consume partials once while retaining files, sibling policy, and set validation."""

    partials = [_split_sibling_partial("H4", "H5"), _split_sibling_partial("H5", "H4")]
    yielded = []

    def reports():
        """Record the single traversal of complete partial report values."""
        for partial in partials:
            yielded.append(partial)
            yield partial

    expected = merge_sorted_media_metadata_reports(partials)
    actual = merge_sorted_media_metadata_reports(reports())

    assert actual == expected
    assert yielded == partials
    assert actual["summary"]["file_count"] == 4
    assert actual["set_validation"]["set_count"] == 2
    assert [item["status"] for item in actual["set_validation"]["sets"]] == ["ready", "ready"]


def test_sorted_report_keeps_lazy_file_error_before_later_partial_generation() -> None:
    """Reject malformed first-file admission before advancing the source iterator."""

    visited = []

    def reports():
        """Fail if eager materialization reads past the invalid file collection."""
        visited.append("first")
        yield {"files": None}
        pytest.fail("File admission must stop before generating the next partial")

    with pytest.raises(TypeError, match="NoneType"):
        merge_sorted_media_metadata_reports(reports())
    assert visited == ["first"]
