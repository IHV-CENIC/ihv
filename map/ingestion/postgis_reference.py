"""Read typed operational boundary geometry from the live PostGIS catalog."""

from __future__ import annotations

import json
from typing import Any, Iterable, Mapping, cast

from map.ingestion.geojson_polygon_geometry import outer_rings_from_geojson
from map.ingestion.live_catalog import LiveCatalogStore
from map.ingestion.spatial_kml import (
    SpatialBoundaryPolygons,
    UGCS_ROUTE_BOUNDARY_TYPE,
    VINEYARD_BLOCK_BOUNDARY_TYPE,
)
from scripts.text_values import collapsed_text as _collapsed_text

BlockPolygons = dict[str, list[list[tuple[float, float]]]]


def block_polygons_from_rows(boundary_rows: Iterable[tuple[Any, ...]]) -> BlockPolygons:
    """Build normalized vineyard-block polygons from PostGIS query rows."""

    block_polygons: BlockPolygons = {}
    for boundary_name, geometry in boundary_rows:
        name = _collapsed_text(boundary_name)
        polygons = outer_rings_from_geojson(geometry)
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


def spatial_boundary_polygons_from_records(
    records: Iterable[dict[str, Any]],
) -> SpatialBoundaryPolygons:
    """Build separate physical-block and UgCS-route polygon mappings from typed records."""

    vineyard_blocks: BlockPolygons = {}
    ugcs_route_boundaries: BlockPolygons = {}
    for record in records:
        boundary_name = _collapsed_text(record.get("boundary_name"))
        boundary_type = _collapsed_text(record.get("boundary_type"))
        polygons = outer_rings_from_geojson(
            cast(str | Mapping[str, object], record.get("geometry"))
        )
        if not boundary_name or not polygons:
            continue
        if boundary_type == VINEYARD_BLOCK_BOUNDARY_TYPE:
            vineyard_blocks.setdefault(boundary_name, []).extend(polygons)
        elif boundary_type == UGCS_ROUTE_BOUNDARY_TYPE:
            ugcs_route_boundaries.setdefault(boundary_name, []).extend(polygons)
        else:
            raise ValueError(f"Unsupported PostGIS boundary type: {boundary_type!r}")
    if not vineyard_blocks:
        raise ValueError("PostGIS returned no canonical vineyard-block polygons")
    return SpatialBoundaryPolygons(vineyard_blocks, ugcs_route_boundaries)


def load_postgis_spatial_boundary_polygons() -> SpatialBoundaryPolygons:
    """Load all typed operational boundary geometry directly from PostGIS."""

    return spatial_boundary_polygons_from_records(load_postgis_boundary_records())


__all__ = [
    "BlockPolygons",
    "block_polygons_from_rows",
    "load_postgis_boundary_records",
    "load_postgis_block_polygons",
    "load_postgis_spatial_boundary_polygons",
    "spatial_boundary_polygons_from_records",
]
