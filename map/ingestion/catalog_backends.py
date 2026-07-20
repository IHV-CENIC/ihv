"""Select the local or live catalog backend for map-ingestion workflows.

The filesystem-backed :class:`CatalogStore` remains owned by ``map.ingestion.store``. This
module owns backend selection and live-only store contracts so CLI and Dagster configuration
paths do not make the local store module responsible for importing the optional PostGIS/pgSTAC
implementation.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Protocol

from map.ingestion.store import CatalogStore as _CatalogStore


class _LiveSpatialCatalogStore(Protocol):
    """Persistence operations required by the live spatial-loader commands."""

    def save_boundary(self, boundary: Mapping[str, Any]) -> str:
        """Persist one parsed boundary and return its live location."""

    def save_sensor(self, sensor: Mapping[str, Any]) -> str:
        """Persist one parsed sensor and return its live location."""


def live_catalog_store_from_settings(
    *,
    store_kind: str | None,
) -> _LiveSpatialCatalogStore:
    """Build the live PostGIS/pgSTAC catalog backend for live-only operations.

    Args:
        store_kind: Selected backend kind. It must be ``"live"`` for this factory.

    Returns:
        An initialized live catalog backend with boundary and sensor persistence operations.

    Raises:
        ValueError: If a non-live backend is selected.
        ImportError: If the live backend dependency is unavailable when initialization begins.
    """

    if str(store_kind or "local").strip().lower() != "live":
        raise ValueError("this command requires --store-kind live")
    from map.ingestion.live_catalog import LiveCatalogStore

    store = LiveCatalogStore.from_env()
    store.initialize()
    return store


def catalog_store_from_settings(
    *,
    store_kind: str | None,
    store_root: str | Path,
) -> Any:
    """Build the configured catalog backend from simple runtime settings.

    Args:
        store_kind: ``"live"`` selects the PostGIS/pgSTAC backend; any other value selects the
            filesystem-backed local store.
        store_root: Root directory for the local store. It is ignored by the live backend.

    Returns:
        A catalog backend implementing the persistence operations used by map ingestion.

    Raises:
        ImportError: If the live backend is selected but its optional database dependency is
            unavailable when the backend is initialized.
    """

    if str(store_kind or "local").strip().lower() == "live":
        return live_catalog_store_from_settings(store_kind=store_kind)
    return _CatalogStore.from_path(store_root)


def catalog_store_from_config(
    config: Mapping[str, Any],
    default_root: str | Path,
) -> Any:
    """Build the configured catalog backend from a Dagster-style mapping.

    Args:
        config: Mapping containing optional ``store_kind`` and ``store_root`` values.
        default_root: Local-store root used when ``config`` does not provide one.

    Returns:
        A catalog backend selected by the mapping.
    """

    return catalog_store_from_settings(
        store_kind=str(config.get("store_kind") or "local"),
        store_root=config.get("store_root") or default_root,
    )


__all__ = [
    "catalog_store_from_config",
    "catalog_store_from_settings",
    "live_catalog_store_from_settings",
]
