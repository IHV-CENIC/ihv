"""Persist, validate, and summarize credential-free PurpleAir history caches."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dashboard.purpleair.historical_request_plan import (
    HISTORICAL_FIELDS as _HISTORICAL_FIELDS,
)


CACHE_SCHEMA_VERSION = 1


def write_history_cache(path: Path, payload: dict[str, Any]) -> None:
    """Atomically persist one credential-free history cache with private permissions.

    Args:
        path: Destination path for the cache JSON.
        payload: Validated source payload containing request windows and rows.

    Side Effects:
        Creates parent directories and atomically replaces ``path`` with a mode-``0600`` file.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(f"{json.dumps(payload, indent=2)}\n", encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(path)


def load_history_cache(path: Path, *, sensor_index: int) -> dict[str, Any]:
    """Load and validate the immutable inputs needed for replay.

    Args:
        path: Existing cache JSON path.
        sensor_index: PurpleAir sensor index the caller expects the cache to contain.

    Returns:
        Validated cache payload.

    Raises:
        ValueError: If the cache is missing or violates its schema, sensor, fields, or request
            contract.
    """

    if not path.is_file():
        raise ValueError(f"PurpleAir history cache does not exist: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("PurpleAir history cache is not an object")
    if payload.get("schemaVersion") != CACHE_SCHEMA_VERSION:
        raise ValueError("PurpleAir history cache schema is unsupported")
    if payload.get("sensorIndex") != sensor_index:
        raise ValueError("PurpleAir history cache belongs to a different sensor")
    if payload.get("fields") != list(_HISTORICAL_FIELDS):
        raise ValueError("PurpleAir history cache fields do not match the active contract")
    requests = payload.get("requests")
    if not isinstance(requests, list) or not requests:
        raise ValueError("PurpleAir history cache has no requests")
    return payload


def cache_summary(payload: dict[str, Any]) -> dict[str, Any]:
    """Return credential-free row and resolution counts for operator review.

    Args:
        payload: Validated history cache payload.

    Returns:
        Sensor identity, request/row counts, per-resolution counts, and timestamp bounds.
    """

    requests = payload["requests"]
    counts: dict[str, int] = {}
    timestamps: list[int] = []
    for request in requests:
        key = str(request["average_minutes"])
        counts[key] = counts.get(key, 0) + len(request["rows"])
        timestamps.extend(row["time_stamp"] for row in request["rows"])
    return {
        "sensorIndex": payload["sensorIndex"],
        "requestCount": len(requests),
        "rowCount": len(timestamps),
        "rowsByAverageMinutes": counts,
        "firstTimestamp": min(timestamps) if timestamps else None,
        "lastTimestamp": max(timestamps) if timestamps else None,
    }


__all__ = [
    "CACHE_SCHEMA_VERSION",
    "cache_summary",
    "load_history_cache",
    "write_history_cache",
]
