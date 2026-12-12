"""Tests for spatial capture-context construction and boundary filtering."""

from __future__ import annotations

from ingestion.spatial.spatial_capture_context import SpatialCaptureContext
from ingestion.spatial.spatial_kml import SpatialBoundaryPolygons


def test_spatial_capture_context_from_classification_normalizes_values() -> None:
    """Classification payloads should produce the same context fields as direct values."""

    context = SpatialCaptureContext.from_classification(
        source=" m3m ",
        classification={
            "asset_class": " drone_multispectral ",
            "modality": " multispectral ",
        },
    )

    assert context == SpatialCaptureContext(
        source="m3m",
        asset_class="drone_multispectral",
        modality="multispectral",
        average_altitude_m=None,
        altitude_summary=None,
    )


def test_spatial_capture_context_filters_big_route_boundaries_by_capture_type() -> None:
    """Big routes require M3M multispectral altitude; I360 is field-block only."""

    boundaries = SpatialBoundaryPolygons(
        vineyard_blocks={"H5": [[(-122.41, 38.49), (-122.39, 38.49)]]},
        ugcs_route_boundaries={
            "Big 1/Still boundary": [[(-122.43, 38.48), (-122.38, 38.48)]],
            "H5 route boundary": [[(-122.43, 38.48), (-122.38, 38.48)]],
        },
    )

    i360_context = SpatialCaptureContext.from_classification(
        source="i360",
        classification={"asset_class": "i360_row_video", "modality": "i360"},
    )
    mini_context = SpatialCaptureContext.from_classification(
        source="mini",
        classification={"asset_class": "drone_rgb_image", "modality": "rgb"},
    )
    low_m3m_context = SpatialCaptureContext.from_classification(
        source="m3m",
        classification={"asset_class": "drone_multispectral", "modality": "multispectral"},
        altitude_summary={
            "altitude_count": 1,
            "average_altitude_m": 50.0,
            "altitude_reference": "relative",
            "altitude_reference_counts": {"relative": 1},
        },
    )
    ellipsoid_m3m_context = SpatialCaptureContext.from_classification(
        source="m3m",
        classification={"asset_class": "drone_multispectral", "modality": "multispectral"},
        altitude_summary={
            "altitude_count": 1,
            "average_altitude_m": 80.0,
            "altitude_reference": "ellipsoid",
            "altitude_reference_counts": {"ellipsoid": 1},
        },
    )
    m3m_context = SpatialCaptureContext.from_classification(
        source="m3m",
        classification={"asset_class": "drone_multispectral", "modality": "multispectral"},
        altitude_summary={
            "altitude_count": 1,
            "average_altitude_m": 50.1,
            "altitude_reference": "relative",
            "altitude_reference_counts": {"relative": 1},
        },
    )

    assert sorted(i360_context.applicable_boundaries(boundaries).ugcs_route_boundaries) == []
    assert sorted(mini_context.applicable_boundaries(boundaries).ugcs_route_boundaries) == [
        "H5 route boundary"
    ]
    assert sorted(low_m3m_context.applicable_boundaries(boundaries).ugcs_route_boundaries) == [
        "H5 route boundary"
    ]
    assert sorted(
        ellipsoid_m3m_context.applicable_boundaries(boundaries).ugcs_route_boundaries
    ) == [
        "Big 1/Still boundary",
        "H5 route boundary",
    ]
    assert sorted(m3m_context.applicable_boundaries(boundaries).ugcs_route_boundaries) == [
        "Big 1/Still boundary",
        "H5 route boundary",
    ]
    assert sorted(i360_context.applicable_boundaries(boundaries).vineyard_blocks) == ["H5"]
