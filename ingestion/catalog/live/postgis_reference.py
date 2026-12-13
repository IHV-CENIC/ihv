"""Read typed operational boundary geometry from the live PostGIS catalog."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from functools import wraps
from typing import Any, Iterable, Mapping, TypeVar, cast

from ingestion.spatial.geojson_polygon_geometry import outer_rings_from_geojson
from ingestion.catalog.live.catalog import LiveCatalogStore
from ingestion.spatial.spatial_kml import (
    SpatialBoundaryPolygons,
    UGCS_ROUTE_BOUNDARY_TYPE,
    VINEYARD_BLOCK_BOUNDARY_TYPE,
)
from common.values.text_values import collapsed_text as _collapsed_text

BlockPolygons = dict[str, list[list[tuple[float, float]]]]

_ReadResult = TypeVar("_ReadResult")
_LOG = logging.getLogger(__name__)
_RETRY_DELAYS_SECONDS = (1, 2, 4, 8, 16)
_TRANSIENT_POSTGIS_STATES = frozenset({"57P01", "57P02", "57P03"})
_TRANSIENT_CONNECTION_MESSAGES = (
    "the database system is shutting down",
    "the database system is starting up",
    "connection timed out",
    "operation timed out",
    "connection refused",
    "server closed the connection unexpectedly",
)


def _is_transient_postgis_connection_error(error: Exception) -> bool:
    """Identify connection outages without retrying credentials or SQL errors."""

    sqlstate = getattr(error, "pgcode", None)
    if sqlstate:
        return sqlstate.startswith("08") or sqlstate in _TRANSIENT_POSTGIS_STATES
    message = str(error).lower()
    return any(fragment in message for fragment in _TRANSIENT_CONNECTION_MESSAGES)


def _retry_postgis_boundary_read(
    read: Callable[[], _ReadResult],
) -> Callable[[], _ReadResult]:
    """Retry transient read-only boundary queries for at most 31 seconds of backoff."""

    @wraps(read)
    def retried() -> _ReadResult:
        from psycopg2 import OperationalError

        attempt = 0
        while True:
            try:
                return read()
            except OperationalError as error:
                if attempt >= len(
                    _RETRY_DELAYS_SECONDS
                ) or not _is_transient_postgis_connection_error(error):
                    raise
                delay = _RETRY_DELAYS_SECONDS[attempt]
                attempt += 1
                _LOG.warning(
                    "Transient PostGIS boundary read failure; retry %s/%s in %s seconds: %s",
                    attempt,
                    len(_RETRY_DELAYS_SECONDS),
                    delay,
                    error,
                )
                time.sleep(delay)

    return retried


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


@_retry_postgis_boundary_read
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


@_retry_postgis_boundary_read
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
