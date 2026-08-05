"""Read typed operational boundary geometry from the live PostGIS catalog."""

from __future__ import annotations

import json
from typing import Any, Iterable

from GIS.scripts.text_normalization import normalize_text
from map.ingestion.live_catalog import LiveCatalogStore
from map.ingestion.boundaries import VINEYARD_BLOCK_BOUNDARY_TYPE

BlockPolygons = dict[str, list[list[tuple[float, float]]]]


def geometry_polygons(value: str | dict[str, Any]) -> list[list[tuple[float, float]]]:
    """Normalize GeoJSON Polygon or MultiPolygon outer rings."""

    geometry = json.loads(value) if isinstance(value, str) else value
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list):
        return []
    if geometry_type == "Polygon":
        polygon_groups = [coordinates]
    elif geometry_type == "MultiPolygon":
        polygon_groups = coordinates
    else:
        return []

    polygons: list[list[tuple[float, float]]] = []
    for polygon_group in polygon_groups:
        if not isinstance(polygon_group, list) or not polygon_group:
            continue
        outer_ring = polygon_group[0]
        if not isinstance(outer_ring, list):
            continue
        points: list[tuple[float, float]] = []
        for point in outer_ring:
            if not isinstance(point, list) or len(point) < 2:
                continue
            try:
                points.append((float(point[0]), float(point[1])))
            except (TypeError, ValueError):
                continue
        if len(points) >= 3:
            polygons.append(points)
    return polygons


def block_polygons_from_rows(boundary_rows: Iterable[tuple[Any, ...]]) -> BlockPolygons:
    """Build normalized vineyard-block polygons from PostGIS query rows."""

    block_polygons: BlockPolygons = {}
    for boundary_name, geometry in boundary_rows:
        name = normalize_text(boundary_name)
        polygons = geometry_polygons(geometry)
        if name and polygons:
            block_polygons.setdefault(name, []).extend(polygons)
    if not block_polygons:
        raise ValueError("PostGIS returned no canonical vineyard-block polygons")
    return block_polygons


def load_postgis_block_polygons() -> BlockPolygons:
    """Query the canonical live vineyard-block table and close the owned connection."""

    store = LiveCatalogStore.from_env()
    try:
        with store.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select boundary_name, ST_AsGeoJSON(geom)
                from {store.schema}.map_catalog_boundaries
                where boundary_type = %s and geom is not null
                order by boundary_name, boundary_id
                """,
                (VINEYARD_BLOCK_BOUNDARY_TYPE,),
            )
            return block_polygons_from_rows(cursor.fetchall())
    finally:
        store.close()


def load_postgis_boundary_records() -> list[dict[str, Any]]:
    """Query all typed boundary records for static map exports."""

    store = LiveCatalogStore.from_env()
    try:
        with store.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select boundary_id, boundary_name, boundary_type, source_uri, bbox,
                       ST_AsGeoJSON(geom)
                from {store.schema}.map_catalog_boundaries
                where geom is not null
                order by boundary_name, boundary_id
                """
            )
            return [
                {
                    "boundary_id": boundary_id,
                    "boundary_name": boundary_name,
                    "boundary_type": boundary_type,
                    "source_uri": source_uri,
                    "bbox": bbox,
                    "geometry": json.loads(geometry),
                }
                for (
                    boundary_id,
                    boundary_name,
                    boundary_type,
                    source_uri,
                    bbox,
                    geometry,
                ) in cursor.fetchall()
            ]
    finally:
        store.close()


__all__ = [
    "BlockPolygons",
    "block_polygons_from_rows",
    "geometry_polygons",
    "load_postgis_boundary_records",
    "load_postgis_block_polygons",
]
