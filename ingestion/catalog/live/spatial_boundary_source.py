"""Load one immutable snapshot of typed spatial boundaries for report work."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import json

from ingestion.catalog.live.postgis_reference import load_postgis_spatial_boundary_polygons
from ingestion.spatial.spatial_kml import (
    BlockPolygons,
    SpatialBoundaryPolygons,
)

POSTGIS_BOUNDARY_SOURCE = "postgis://gis/map_catalog_boundaries"


@dataclass(frozen=True)
class SpatialBoundarySnapshot:
    """Typed polygons plus the exact source revision used by one report step."""

    polygons: SpatialBoundaryPolygons
    source: str | None
    revision: str


def load_spatial_boundary_snapshot(
    source: str | None,
    *,
    block_polygons: BlockPolygons | None = None,
) -> SpatialBoundarySnapshot | None:
    """Load typed boundaries from PostGIS or injected test polygons.

    Current-data consumers deliberately accept only :data:`POSTGIS_BOUNDARY_SOURCE`. Archive
    import/export code must call the explicit KML/KMZ parser instead of routing a snapshot file
    through this operational owner.
    """

    if block_polygons is not None:
        polygons = SpatialBoundaryPolygons.vineyard_only(block_polygons)
        return _snapshot(polygons, str(source).strip() if source else None)
    source_text = str(source or "").strip()
    if not source_text:
        return None
    if source_text != POSTGIS_BOUNDARY_SOURCE:
        raise ValueError(
            "Current GIS boundary source must be "
            f"{POSTGIS_BOUNDARY_SOURCE!r}; use an explicit KML/KMZ archive function for "
            f"{source_text!r}"
        )
    polygons = load_postgis_spatial_boundary_polygons()
    if not polygons.vineyard_blocks and not polygons.ugcs_route_boundaries:
        return None
    return _snapshot(polygons, source_text)


def _snapshot(
    polygons: SpatialBoundaryPolygons,
    source: str | None,
) -> SpatialBoundarySnapshot:
    """Return a deterministic revision for one normalized polygon snapshot."""

    payload = {
        "vineyard_blocks": _polygon_payload(polygons.vineyard_blocks),
        "ugcs_route_boundaries": _polygon_payload(polygons.ugcs_route_boundaries),
    }
    revision = hashlib.sha256(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).hexdigest()
    return SpatialBoundarySnapshot(polygons=polygons, source=source, revision=revision)


def _polygon_payload(
    polygons_by_id: Mapping[str, Sequence[Sequence[tuple[float, float]]]],
) -> dict[str, list[list[list[float]]]]:
    """Normalize polygon coordinates for deterministic revision hashing."""

    return {
        str(boundary_id): [
            [[float(longitude), float(latitude)] for longitude, latitude in polygon]
            for polygon in polygons
        ]
        for boundary_id, polygons in sorted(polygons_by_id.items())
    }


__all__ = [
    "POSTGIS_BOUNDARY_SOURCE",
    "SpatialBoundarySnapshot",
    "load_spatial_boundary_snapshot",
]
