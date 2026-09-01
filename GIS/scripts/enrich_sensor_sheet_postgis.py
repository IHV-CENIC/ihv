"""Load the canonical sensor and vineyard-block reference from live PostGIS."""

from __future__ import annotations

from dataclasses import dataclass
import json
from collections import Counter
from typing import Any, Iterable

from GIS.scripts.coordinate_parsing import format_coordinate_pair
from GIS.scripts.sensor_inventory_policy import is_ignored_sensor_identity
from scripts.text_values import collapsed_text as _collapsed_text
from map.ingestion.live_catalog import LiveCatalogStore
from map.ingestion.postgis_reference import block_polygons_from_rows
from scripts.ihv_sorter.block_polygon_lookup import build_block_bounds

BlockPolygons = dict[str, list[list[tuple[float, float]]]]
BlockBounds = dict[str, list[tuple[float, float, float, float]]]


@dataclass(frozen=True)
class PostGISReference:
    """Canonical sensor rows and vineyard polygons loaded from PostGIS."""

    sensors: list[dict[str, Any]]
    sensors_by_name: dict[str, dict[str, Any]]
    sensors_by_dev_eui: dict[str, dict[str, Any]]
    block_polygons: BlockPolygons
    block_bounds: BlockBounds


def build_postgis_reference(
    sensor_rows: Iterable[tuple[Any, ...]],
    boundary_rows: Iterable[tuple[Any, ...]],
) -> PostGISReference:
    """Build normalized lookup maps from direct PostGIS query rows."""

    sensors: list[dict[str, Any]] = []
    for sensor_name, dev_eui, block_id, altitude_m, lon, lat, record in sensor_rows:
        name = _collapsed_text(sensor_name)
        if not name:
            continue
        payload = json.loads(record) if isinstance(record, str) else dict(record or {})
        normalized_eui = _collapsed_text(dev_eui).lower()
        if is_ignored_sensor_identity(device_name=name, dev_eui=normalized_eui):
            continue
        sensors.append(
            {
                "device_name": name,
                "dev_eui": normalized_eui,
                "block": _collapsed_text(block_id),
                "altitude_asl_m": float(altitude_m) if altitude_m is not None else None,
                "postgis_coords": format_coordinate_pair(lat=float(lat), lon=float(lon)),
                "record": payload,
            }
        )
    if not sensors:
        raise ValueError("PostGIS returned no canonical sensor rows")

    block_polygons = block_polygons_from_rows(boundary_rows)

    sensors.sort(key=lambda item: item["device_name"])
    sensors_by_name = {item["device_name"]: item for item in sensors}
    sensors_by_dev_eui: dict[str, dict[str, Any]] = {}
    for item in sorted(
        sensors,
        key=lambda candidate: (
            " Sensor " in candidate["device_name"],
            candidate["device_name"],
        ),
    ):
        if item["dev_eui"]:
            sensors_by_dev_eui.setdefault(item["dev_eui"], item)
    return PostGISReference(
        sensors=sensors,
        sensors_by_name=sensors_by_name,
        sensors_by_dev_eui=sensors_by_dev_eui,
        block_polygons=block_polygons,
        block_bounds=build_block_bounds(block_polygons),
    )


def load_postgis_reference() -> PostGISReference:
    """Read the live PostGIS sensor and vineyard-block reference through canonical settings."""

    store = LiveCatalogStore.from_env()
    try:
        with store.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select sensor_name, dev_eui, block_id, altitude_asl_m,
                       ST_X(geom), ST_Y(geom), record
                from {store.schema}.map_catalog_sensors
                where geom is not null
                order by sensor_name, sensor_id
                """
            )
            sensor_rows = cursor.fetchall()
            cursor.execute(
                f"""
                select boundary_name, ST_AsGeoJSON(geom)
                from {store.schema}.map_catalog_boundaries
                where boundary_type = %s and geom is not null
                order by boundary_name, boundary_id
                """,
                ("vineyard_block",),
            )
            boundary_rows = cursor.fetchall()
        return build_postgis_reference(sensor_rows, boundary_rows)
    finally:
        store.close()


def merge_rows_with_postgis(
    rows: list[dict[str, str]],
    *,
    fieldnames: list[str],
    reference: PostGISReference,
) -> list[dict[str, str]]:
    """Append any canonical PostGIS sensor rows missing from the maintained sheet."""

    eui_counts = Counter(
        sensor["dev_eui"] for sensor in reference.sensors if sensor["dev_eui"]
    )
    merged: list[dict[str, str]] = []
    seen_unique_euis: set[str] = set()
    for source_row in rows:
        row = dict(source_row)
        row_name = _collapsed_text(row.get("Device Name"))
        row_eui = _collapsed_text(row.get("euid")).lower()
        canonical = reference.sensors_by_dev_eui.get(row_eui) if row_eui else None
        if isinstance(canonical, dict) and eui_counts[row_eui] == 1:
            if row_eui in seen_unique_euis:
                continue
            seen_unique_euis.add(row_eui)
            if row_name not in reference.sensors_by_name:
                record = canonical["record"]
                row.update(
                    {
                        "Device Name": canonical["device_name"],
                        "Label": _collapsed_text(record.get("label")),
                        "Description": _collapsed_text(record.get("description")),
                        "Slope": _collapsed_text(record.get("slope")),
                        "Fix": _collapsed_text(record.get("fix")),
                        "IDB Device Name": _collapsed_text(record.get("idb_device_name")),
                    }
                )
        merged.append(row)
    existing_names = {_collapsed_text(row.get("Device Name")) for row in merged}
    for sensor in reference.sensors:
        if sensor["device_name"] in existing_names:
            continue
        record = sensor["record"]
        row = {field: "" for field in fieldnames}
        row.update(
            {
                "Device Name": sensor["device_name"],
                "Block": sensor["block"],
                "Label": _collapsed_text(record.get("label")),
                "Description": _collapsed_text(record.get("description")),
                "Slope": _collapsed_text(record.get("slope")),
                "Fix": _collapsed_text(record.get("fix")),
                "IDB Device Name": _collapsed_text(record.get("idb_device_name")),
                "euid": sensor["dev_eui"],
            }
        )
        merged.append(row)
        existing_names.add(sensor["device_name"])
    return merged


__all__ = [
    "BlockBounds",
    "BlockPolygons",
    "PostGISReference",
    "build_postgis_reference",
    "load_postgis_reference",
    "merge_rows_with_postgis",
]
