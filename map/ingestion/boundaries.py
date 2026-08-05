"""Build typed live-catalog boundary records from KML and KMZ sources.

This module adapts parsed KML/KMZ polygon placemarks into the JSON-style records consumed by
``LiveCatalogStore.save_boundary`` and the ``load-boundaries`` CLI command.  It keeps stable
boundary IDs, GeoJSON MultiPolygon serialization, bounding boxes, and source metadata in one
place so live PostGIS loading and local tests share the same representation.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
import re
from typing import Any

from map.ingestion.spatial_kml import Coordinate, parse_kml_polygons
from map.ingestion.spatial_route_boundaries import is_route_boundary

VINEYARD_BLOCK_BOUNDARY_TYPE = "vineyard_block"
UGCS_ROUTE_BOUNDARY_TYPE = "ugcs_route_boundary"


def boundary_records_from_source(
    source: str | Path,
) -> list[dict[str, Any]]:
    """Build live-catalog boundary records from a KML/KMZ boundary source.

    Args:
        source: KML or KMZ path containing polygon placemarks.
    Returns:
        Boundary records sorted by placemark name and automatically typed as vineyard blocks or
        UgCS route boundaries. Records without valid three-point polygon rings are skipped.

    Raises:
        OSError: If the source file cannot be opened by the KML/KMZ parser.
        zipfile.BadZipFile: If a KMZ source is not a valid ZIP archive.

    Examples:
        >>> records = boundary_records_from_source("map/fixtures/blocks.kml")
        >>> records[0]["boundary_type"]
        'vineyard_block'
    """

    source_path = Path(source)
    records: list[dict[str, Any]] = []
    for boundary_name, polygons in sorted(parse_kml_polygons(source_path).items()):
        geometry = _multi_polygon_geojson(polygons)
        if geometry is None:
            continue
        boundary_type = boundary_type_for_name(boundary_name)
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


def boundary_type_for_name(boundary_name: str) -> str:
    """Return the canonical PostGIS type for one named boundary.

    UgCS mission envelopes such as ``Big 1/Still boundary`` span multiple vineyard blocks. They
    remain queryable geometry, but must never share the block type used by nearest-block lookup
    and sorting.
    """

    if is_route_boundary(boundary_name):
        return UGCS_ROUTE_BOUNDARY_TYPE
    return VINEYARD_BLOCK_BOUNDARY_TYPE


def _boundary_id(boundary_type: str, boundary_name: str) -> str:
    """Return the stable boundary identifier for one named placemark.

    Args:
        boundary_type: Boundary namespace such as ``"vineyard_block"``.
        boundary_name: Human-readable placemark name from the KML source.

    Returns:
        ``<boundary_type>:<slug>`` where the slug is lowercase, dash-separated, and falls back
        to ``"unnamed"`` when the placemark has no usable name.
    """

    slug = re.sub(r"[^a-z0-9]+", "-", boundary_name.lower()).strip("-")
    return f"{boundary_type}:{slug or 'unnamed'}"


def _multi_polygon_geojson(
    polygons: Sequence[Sequence[Coordinate]],
) -> dict[str, Any] | None:
    """Return GeoJSON MultiPolygon geometry for valid polygon rings.

    Args:
        polygons: Parsed polygon coordinate rings in ``(lon, lat)`` order.

    Returns:
        GeoJSON ``MultiPolygon`` geometry with closed rings, or ``None`` when no input polygon
        has at least three coordinates.
    """

    rings = [_closed_ring(polygon) for polygon in polygons if len(polygon) >= 3]
    rings = [ring for ring in rings if ring is not None]
    if not rings:
        return None
    return {
        "type": "MultiPolygon",
        "coordinates": [[ring] for ring in rings],
    }


def _closed_ring(polygon: Sequence[Coordinate]) -> list[list[float]] | None:
    """Return a closed GeoJSON ring for one parsed polygon.

    Args:
        polygon: Parsed polygon coordinates in ``(lon, lat)`` order.

    Returns:
        A GeoJSON-compatible coordinate ring with float values and a duplicated closing point,
        or ``None`` when fewer than three points are present.
    """

    ring = [[float(lon), float(lat)] for lon, lat in polygon]
    if len(ring) < 3:
        return None
    if ring[0] != ring[-1]:
        ring.append(list(ring[0]))
    return ring


def _bbox(polygons: Sequence[Sequence[Coordinate]]) -> list[float]:
    """Return the bounding box for parsed boundary polygons.

    Args:
        polygons: Parsed polygon coordinate rings in ``(lon, lat)`` order.

    Returns:
        Bounding box as ``[min_lon, min_lat, max_lon, max_lat]``.

    Raises:
        ValueError: If ``polygons`` contains no coordinates.
    """

    points = [(float(lon), float(lat)) for polygon in polygons for lon, lat in polygon]
    lons = [lon for lon, _ in points]
    lats = [lat for _, lat in points]
    return [min(lons), min(lats), max(lons), max(lats)]
