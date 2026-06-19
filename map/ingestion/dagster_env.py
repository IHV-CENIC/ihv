"""Environment readers for map-ingestion Dagster configuration."""

from __future__ import annotations

import os


def store_root_default() -> str:
    """Return the default map-ingestion catalog root."""

    return os.environ.get("MAP_INGESTION_STORE_ROOT", "map/.local-ingestion")


def bool_env(name: str, default: bool = False) -> bool:
    """Return an environment flag as a boolean."""

    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def int_env(name: str, default: int) -> int:
    """Return an integer environment setting."""

    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return int(value)


__all__ = ["bool_env", "int_env", "store_root_default"]
