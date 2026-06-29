"""Tests for spatial capture-context construction and boundary filtering."""

from __future__ import annotations

from map.ingestion.spatial_capture_context import SpatialCaptureContext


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
    )


def test_spatial_capture_context_filters_big_route_boundaries_by_capture_type() -> None:
    """Big-number route boundaries apply only to M3M multispectral captures."""

    polygons = {
        "Big 1/Still boundary": [[(-122.43, 38.48), (-122.38, 38.48)]],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49)]],
    }

    mini_context = SpatialCaptureContext.from_classification(
        source="mini",
        classification={"asset_class": "drone_rgb_image", "modality": "rgb"},
    )
    m3m_context = SpatialCaptureContext.from_classification(
        source="m3m",
        classification={"asset_class": "drone_multispectral", "modality": "multispectral"},
    )

    assert sorted(mini_context.applicable_polygons(polygons)) == ["H5"]
    assert sorted(m3m_context.applicable_polygons(polygons)) == [
        "Big 1/Still boundary",
        "H5",
    ]
