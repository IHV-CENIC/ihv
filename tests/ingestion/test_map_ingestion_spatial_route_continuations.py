"""Tests for time, route-identity, and altitude-aware continuation detection."""

from __future__ import annotations

from ingestion.spatial import spatial_route_continuations
from ingestion.spatial.spatial_set_relations import annotate_spatial_set_relations


def test_route_continuation_owner_exports_thresholds_and_annotation() -> None:
    """Keep continuation thresholds explicit and report-facing."""

    assert spatial_route_continuations.__all__ == [
        "ROUTE_CONTINUATION_HIGH_POINT_RATIO",
        "ROUTE_CONTINUATION_MAX_GAP_SECONDS",
        "ROUTE_CONTINUATION_MAX_MEAN_ALTITUDE_DIFFERENCE_M",
        "ROUTE_CONTINUATION_MIN_POINT_RATIO",
        "annotate_route_continuations",
        "pacific_capture_day",
    ]


def test_adjacent_same_route_sets_form_high_confidence_continuation() -> None:
    """A battery-sized gap plus matching route and altitude produces one chain."""

    first = _route_record(
        "first",
        "M3M/DJI_202605271323_002",
        start="132300",
        end="133624",
        route_count=197,
        point_count=197,
        average_altitude_m=98.5,
        covered_indexes=[0, 1, 2],
    )
    second = _route_record(
        "second",
        "M3M/DJI_202605271338_003",
        start="134050",
        end="140850",
        route_count=500,
        point_count=500,
        average_altitude_m=105.9,
        covered_indexes=[2, 3, 4],
    )

    annotated = annotate_spatial_set_relations([second, first])
    by_id = {item["set_id"]: item for item in annotated}
    candidate = by_id["first"]["extracted_metadata"]["route_continuation_candidates"][0]

    assert candidate["route_boundary_id"] == "Big 2/Still boundary"
    assert candidate["confidence"] == "high"
    assert candidate["altitude_compatibility"] == "compatible"
    assert candidate["max_mean_altitude_difference_m"] == 7.4
    assert candidate["max_gap_seconds"] == 266.0
    assert candidate["summed_route_identity_percent"] == 200.0
    assert candidate["combined_coverage_percent"] == 62.5
    assert candidate["summed_coverage_percent"] == 75.0
    assert candidate["overlap_coverage_percent"] == 12.5
    assert candidate["member_set_ids"] == ["first", "second"]
    assert (
        by_id["second"]["extracted_metadata"]["route_continuation_candidates"][0] == candidate
    )
    assert by_id["first"]["sorting_candidate"]["status"] == "needs_review"
    assert (
        "UgCS route Big 2/Still boundary" in by_id["first"]["sorting_candidate"]["reasons"][0]
    )


def test_incompatible_altitudes_do_not_form_route_continuation() -> None:
    """Time and route agreement cannot join missions flown at different heights."""

    first = _route_record(
        "low",
        "M3M/DJI_202605271323_002",
        start="132300",
        end="133624",
        route_count=197,
        point_count=197,
        average_altitude_m=20.0,
    )
    second = _route_record(
        "high",
        "M3M/DJI_202605271338_003",
        start="134050",
        end="140850",
        route_count=500,
        point_count=500,
        average_altitude_m=80.0,
    )

    annotated = annotate_spatial_set_relations([first, second])

    assert all(
        "route_continuation_candidates" not in item["extracted_metadata"] for item in annotated
    )
    assert all(item["sorting_candidate"]["status"] == "ready" for item in annotated)


def test_missing_altitude_lowers_route_continuation_confidence() -> None:
    """Missing AGL evidence remains visible but cannot produce high confidence."""

    first = _route_record(
        "first",
        "M3M/DJI_202605271502_006",
        start="150200",
        end="152703",
        route_count=95,
        point_count=100,
        average_altitude_m=None,
    )
    second = _route_record(
        "second",
        "M3M/DJI_202605271529_007",
        start="153344",
        end="154803",
        route_count=82,
        point_count=100,
        average_altitude_m=138.2,
    )

    annotated = annotate_spatial_set_relations([first, second])
    candidate = annotated[0]["extracted_metadata"]["route_continuation_candidates"][0]

    assert candidate["confidence"] == "medium"
    assert candidate["altitude_compatibility"] == "unknown"


def test_route_continuation_never_crosses_pacific_calendar_day() -> None:
    """An apparently short midnight gap cannot join two Pacific-local capture days."""

    first = _route_record(
        "first",
        "M3M/DJI_202605272350_001",
        start="235000",
        end="235900",
        route_count=100,
        point_count=100,
        average_altitude_m=80.0,
    )
    second = _route_record(
        "second",
        "M3M/DJI_202605280005_002",
        start="000500",
        end="001000",
        route_count=100,
        point_count=100,
        average_altitude_m=82.0,
    )
    for file_record in second["files"]:
        file_record["filename_metadata"]["date_token"] = "20260528"
    # Deliberately stale report dates prove that actual capture timestamps own the day gate.
    second["extracted_metadata"]["capture_date"] = "2026-05-27"
    second["sorting_candidate"]["capture_date"] = "2026-05-27"

    annotated = annotate_spatial_set_relations([first, second])

    assert all(
        "route_continuation_candidates" not in item["extracted_metadata"] for item in annotated
    )


def test_route_continuation_compares_path_fallback_as_pacific_time() -> None:
    """Path-only and metadata timestamps share one aware Pacific time basis."""

    first = _route_record(
        "first",
        "M3M/DJI_20260527150200_006",
        start="150200",
        end="150900",
        route_count=95,
        point_count=100,
        average_altitude_m=128.3,
    )
    first["files"] = []
    second = _route_record(
        "second",
        "M3M/DJI_202605271510_007",
        start="151000",
        end="152000",
        route_count=82,
        point_count=100,
        average_altitude_m=138.2,
    )

    annotated = annotate_spatial_set_relations([first, second])

    candidate = annotated[0]["extracted_metadata"]["route_continuation_candidates"][0]
    assert candidate["max_gap_seconds"] == 480.0
    assert {item["first_timestamp"][-6:] for item in candidate["contributions"]} == {"-07:00"}


def _route_record(
    set_id: str,
    path: str,
    *,
    start: str,
    end: str,
    route_count: int,
    point_count: int,
    average_altitude_m: float | None,
    covered_indexes: list[int] | None = None,
) -> dict[str, object]:
    """Return one compact M3M route set."""

    route_id = "Big 2/Still boundary"
    altitude = (
        {
            "altitude_count": point_count,
            "altitude_reference": "ellipsoid",
            "average_altitude_m": average_altitude_m,
        }
        if average_altitude_m is not None
        else {}
    )
    indexes = covered_indexes or []
    return {
        "set_id": set_id,
        "relative_set_path": path,
        "classification": {"asset_class": "drone_multispectral"},
        "files": [
            _media_file(start),
            _media_file(end),
        ],
        "extracted_metadata": {
            "source": "m3m",
            "capture_date": "2026-05-27",
            "altitude_summary": altitude,
            "spatial_assignment": {
                "point_count": point_count,
                "route_boundary_counts": {route_id: route_count},
                "boundary_fit": {
                    "field_blocks": [],
                    "contained_field_blocks": [],
                    "ugcs_route_boundaries": [
                        {
                            "route_boundary_id": route_id,
                            "sample_count": 8,
                            "covered_sample_count": len(indexes),
                            "covered_sample_indexes": indexes,
                            "coverage_percent": len(indexes) / 8 * 100,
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
    }


def _media_file(time_token: str) -> dict[str, object]:
    """Return one primary-media file timestamp."""

    return {
        "role": "media",
        "media_kind": "raster",
        "filename_metadata": {
            "date_token": "20260527",
            "time_token": time_token,
        },
    }
