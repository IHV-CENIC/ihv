"""Shared capture contexts and explicit block/route boundaries for assignment tests."""

from __future__ import annotations

from ingestion.spatial.spatial_capture_context import SpatialCaptureContext
from ingestion.spatial.spatial_kml import SpatialBoundaryPolygons


M3M_MULTISPECTRAL_CONTEXT = SpatialCaptureContext.from_values(
    source="m3m",
    asset_class="drone_multispectral",
    modality="multispectral",
    average_altitude_m=80.0,
    altitude_summary={
        "altitude_count": 1,
        "average_altitude_m": 80.0,
        "altitude_reference": "relative",
        "altitude_reference_counts": {"relative": 1},
    },
)


MINI_RGB_CONTEXT = SpatialCaptureContext.from_values(
    source="mini",
    asset_class="drone_rgb_image",
    modality="rgb",
)


I360_CONTEXT = SpatialCaptureContext.from_values(
    source="i360",
    asset_class="i360_row_video",
    modality="i360",
)


def spatial_boundaries(
    polygons: dict[str, list[list[tuple[float, float]]]],
    *,
    route_ids: set[str] | None = None,
) -> SpatialBoundaryPolygons:
    """Build explicitly categorized test boundaries from compact fixtures."""

    routes = route_ids or set()
    return SpatialBoundaryPolygons(
        vineyard_blocks={key: value for key, value in polygons.items() if key not in routes},
        ugcs_route_boundaries={key: value for key, value in polygons.items() if key in routes},
    )
