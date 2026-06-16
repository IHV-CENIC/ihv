"""Boundary loading helpers for live map catalog tables."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
import re
from typing import Any

from map.ingestion.spatial_assignment import Coordinate, parse_kml_polygons

DEFAULT_BOUNDARY_SOURCE = "GIS/IHV 2026-05-26.kmz"
DEFAULT_BOUNDARY_TYPE = "vineyard_block"


def boundary_records_from_source(
    source: str | Path = DEFAULT_BOUNDARY_SOURCE,
    *,
    boundary_type: str = DEFAULT_BOUNDARY_TYPE,
) -> list[dict[str, Any]]:
    """Build live-catalog boundary records from a KML/KMZ boundary source."""

    source_path = Path(source)
    records: list[dict[str, Any]] = []
    for boundary_name, polygons in sorted(parse_kml_polygons(source_path).items()):
        geometry = _multi_polygon_geojson(polygons)
        if geometry is None:
            continue
        records.append(
            {
                "boundary_id": _boundary_id(boundary_type, boundary_name),
                "boundary_name": boundary_name,
                "boundary_type": boundary_type,
                "source_uri": str(source_path),
                "geometry": geometry,
                "bbox": _bbox(polygons),
                "polygon_count": len(polygons),
            }
        )
    return records


def _boundary_id(boundary_type: str, boundary_name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", boundary_name.lower()).strip("-")
    return f"{boundary_type}:{slug or 'unnamed'}"


def _multi_polygon_geojson(
    polygons: Sequence[Sequence[Coordinate]],
) -> dict[str, Any] | None:
    rings = [_closed_ring(polygon) for polygon in polygons if len(polygon) >= 3]
    rings = [ring for ring in rings if ring is not None]
    if not rings:
        return None
    return {
        "type": "MultiPolygon",
        "coordinates": [[ring] for ring in rings],
    }


def _closed_ring(polygon: Sequence[Coordinate]) -> list[list[float]] | None:
    ring = [[float(lon), float(lat)] for lon, lat in polygon]
    if len(ring) < 3:
        return None
    if ring[0] != ring[-1]:
        ring.append(list(ring[0]))
    return ring


def _bbox(polygons: Sequence[Sequence[Coordinate]]) -> list[float]:
    points = [(float(lon), float(lat)) for polygon in polygons for lon, lat in polygon]
    lons = [lon for lon, _ in points]
    lats = [lat for _, lat in points]
    return [min(lons), min(lats), max(lons), max(lats)]
