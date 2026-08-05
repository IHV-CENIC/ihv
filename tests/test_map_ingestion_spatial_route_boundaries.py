"""Tests for spatial route-boundary predicates and review helpers."""

from __future__ import annotations

from map.ingestion.spatial_route_boundaries import (
    big_route_boundaries_apply_to,
    field_blocks_only_for_capture,
    filter_big_route_boundaries_for_capture,
    route_boundary_assignment_id,
    route_boundary_review_reason,
)


def test_route_boundary_assignment_id_reads_only_explicit_route_evidence() -> None:
    """Field-block fields cannot masquerade as route-boundary evidence."""

    assert (
        route_boundary_assignment_id({"route_boundary_id": "Big 2/Still boundary"})
        == "Big 2/Still boundary"
    )
    assert route_boundary_assignment_id({"block_id": "Big 2/Still boundary"}) is None
    assert route_boundary_assignment_id({"route_boundary_id": "H5"}) is None
    assert route_boundary_assignment_id(None) is None


def test_route_boundary_review_reason_names_required_field_block_review() -> None:
    """Route-boundary review text should stay centralized for sorting candidates."""

    assert (
        route_boundary_review_reason("Big 2/Still boundary")
        == "route boundary Big 2/Still boundary requires field-block review"
    )


def test_big_route_boundaries_require_m3m_multispectral_supported_altitude_above_50m() -> None:
    """Big-number routes require M3M multispectral supported altitude above 50 m."""

    assert big_route_boundaries_apply_to(
        source="m3m",
        asset_class="drone_multispectral",
        modality="multispectral",
        average_altitude_m=50.1,
        altitude_summary={
            "altitude_count": 3,
            "altitude_reference": "relative",
            "altitude_reference_counts": {"relative": 3},
        },
    )
    assert not big_route_boundaries_apply_to(
        source="m3m",
        asset_class="drone_multispectral",
        modality="multispectral",
        average_altitude_m=50.0,
        altitude_summary={
            "altitude_count": 3,
            "altitude_reference": "relative",
            "altitude_reference_counts": {"relative": 3},
        },
    )
    assert big_route_boundaries_apply_to(
        source="m3m",
        asset_class="drone_multispectral",
        modality="multispectral",
        average_altitude_m=80.0,
        altitude_summary={
            "altitude_count": 3,
            "altitude_reference": "ellipsoid",
            "altitude_reference_counts": {"ellipsoid": 3},
        },
    )
    assert not big_route_boundaries_apply_to(
        source="m3m",
        asset_class="drone_multispectral",
        modality="multispectral",
        average_altitude_m=80.0,
        altitude_summary={
            "altitude_count": 3,
            "altitude_reference": "gps",
            "altitude_reference_counts": {"gps": 3},
        },
    )
    assert not big_route_boundaries_apply_to(
        source="mini",
        asset_class="drone_multispectral",
        modality="multispectral",
        average_altitude_m=80.0,
        altitude_summary={
            "altitude_count": 3,
            "altitude_reference": "relative",
            "altitude_reference_counts": {"relative": 3},
        },
    )


def test_i360_route_filter_keeps_only_field_blocks() -> None:
    """I360 matching should ignore route-boundary polygons entirely."""

    polygons = {
        "Big 1/Still boundary": [[(0.0, 0.0), (1.0, 0.0)]],
        "H5 route boundary": [[(0.0, 0.0), (1.0, 0.0)]],
        "H5": [[(0.0, 0.0), (1.0, 0.0)]],
    }

    assert field_blocks_only_for_capture(source="i360")
    assert not field_blocks_only_for_capture(source="insta360")
    assert sorted(
        filter_big_route_boundaries_for_capture(
            polygons,
            source="i360",
            asset_class="i360_row_video",
            modality="i360",
        )
    ) == ["H5"]
