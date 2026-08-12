"""Tests for direct spatial boundary-label and capture-policy owners."""

from __future__ import annotations

from importlib.util import find_spec

from map.ingestion import spatial_boundary_labels, spatial_capture_boundary_policy
from map.ingestion.spatial_capture_boundary_policy import (
    big_route_boundaries_apply_to,
    field_blocks_only_for_capture,
    filter_big_route_boundaries_for_capture,
)


def test_boundary_label_and_capture_policy_owners_have_direct_surfaces() -> None:
    """Keep label classification separate from source and altitude policy."""

    assert spatial_boundary_labels.__all__ == [
        "FIELD_BLOCK_KIND",
        "ROUTE_BOUNDARY_KIND",
        "boundary_kind",
        "is_big_route_boundary",
        "is_route_boundary",
    ]
    assert spatial_capture_boundary_policy.__all__ == [
        "BIG_ROUTE_BOUNDARY_MIN_AVERAGE_AGL_M",
        "SINGLE_BLOCK_SOURCE_TOKENS",
        "big_route_boundaries_apply_to",
        "field_blocks_only_for_capture",
        "filter_big_route_boundaries_for_capture",
    ]
    for name in spatial_boundary_labels.__all__:
        assert name not in spatial_capture_boundary_policy.__dict__
    for name in spatial_capture_boundary_policy.__all__:
        assert name not in spatial_boundary_labels.__dict__
    assert spatial_boundary_labels.boundary_kind("H5") == "field_block"
    assert spatial_boundary_labels.boundary_kind("H5 route boundary") == "route_boundary"
    assert spatial_boundary_labels.is_big_route_boundary("Big 2/Still boundary")
    assert not spatial_boundary_labels.is_big_route_boundary("H5 route boundary")
    assert find_spec("map.ingestion.spatial_route_boundaries") is None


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
