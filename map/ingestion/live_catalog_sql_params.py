"""Build pure SQL parameters for the live map catalog writers.

The six parameter operations are public here; the dataset-record contract remains owned by the
``dataset_contracts`` module and is a private type dependency.
"""

from __future__ import annotations

import json
from typing import Any, Mapping

from map.ingestion.dataset_contracts import DatasetRecord as _DatasetRecord


def json_adapter(value: Any) -> Any:
    """Return a psycopg JSON adapter without importing psycopg at module import time."""

    try:
        from psycopg2.extras import Json
    except ImportError:
        return value

    return Json(value)


def dataset_params(record: _DatasetRecord) -> dict[str, Any]:
    """Return SQL parameters for one dataset upsert."""

    payload = record.to_dict()
    return {
        "dataset_id": record.dataset_id,
        "asset_class": record.asset_class,
        "modality": str(payload["modality"]),
        "block_id": record.block_id,
        "capture_start": str(payload["capture_start"]),
        "capture_end": str(payload["capture_end"]),
        "processing_state": record.processing_state,
        "storage_uri": str(payload["storage_uri"]),
        "bbox": json_adapter(payload.get("bbox")) if payload.get("bbox") else None,
        "record": json_adapter(payload),
        "geometry": geojson_text(payload.get("geometry")),
        "capture_path": geojson_text(payload.get("capture_path")),
        "footprint": geojson_text(payload.get("footprint")),
        "created_at": payload["created_at"],
        "updated_at": payload["updated_at"],
        "processed_date": payload["processed_date"],
    }


def boundary_params(boundary: Mapping[str, Any]) -> dict[str, Any]:
    """Return SQL parameters for one boundary upsert."""

    return {
        "boundary_id": str(boundary["boundary_id"]),
        "boundary_type": str(boundary["boundary_type"]),
        "boundary_name": str(boundary["boundary_name"]),
        "source_uri": str(boundary["source_uri"]),
        "bbox": json_adapter(boundary.get("bbox")) if boundary.get("bbox") else None,
        "record": json_adapter(dict(boundary)),
        "geometry": geojson_text(boundary.get("geometry")),
    }


def sensor_params(sensor: Mapping[str, Any]) -> dict[str, Any]:
    """Return SQL parameters for one sensor upsert."""

    return {
        "sensor_id": str(sensor["sensor_id"]),
        "sensor_name": str(sensor["sensor_name"]),
        "block_id": sensor.get("block_id"),
        "dev_eui": sensor.get("dev_eui"),
        "source_uri": str(sensor["source_uri"]),
        "coordinate_source": str(sensor["coordinate_source"]),
        "record": json_adapter(dict(sensor)),
        "geometry": geojson_text(sensor.get("geometry")),
    }


def dataset_geometry_params(record: Mapping[str, Any], geometry: str) -> dict[str, Any]:
    """Return SQL parameters for one dataset geometry upsert."""

    return {
        "dataset_id": str(record["dataset_id"]),
        "block_id": record.get("block_id"),
        "source_uri": str(record["source_uri"]),
        "bbox": json_adapter(record.get("bbox")) if record.get("bbox") else None,
        "record": json_adapter(dict(record)),
        "geometry": geometry,
    }


def geojson_text(value: Any) -> str | None:
    """Serialize a GeoJSON mapping for PostGIS GeoJSON constructors."""

    if isinstance(value, Mapping):
        return json.dumps(dict(value), sort_keys=True)
    return None


__all__ = [
    "boundary_params",
    "dataset_geometry_params",
    "dataset_params",
    "geojson_text",
    "json_adapter",
    "sensor_params",
]
