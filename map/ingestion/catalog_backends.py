"""Define catalog component contracts and select local or live implementations.

Both composition roots expose explicit dataset and related-record query/write owners alongside
STAC and audit owners. Live spatial loaders remain separate because boundaries and sensors are
not supported by the report-local filesystem backend.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence

from map.ingestion.dataset_contracts import DatasetRecord
from map.ingestion.store import CatalogStore as _CatalogStore


class DatasetQuery(Protocol):
    """Dataset read operations shared by local and live backends."""

    def load(self, dataset_id: str) -> DatasetRecord:
        """Load one validated dataset."""
        ...

    def list(self) -> list[DatasetRecord]:
        """Load all datasets in stable identifier order."""
        ...


class DatasetWriter(Protocol):
    """Dataset mutation operations shared by local and live backends."""

    def save(self, record: DatasetRecord) -> str | Path:
        """Persist a registered dataset."""
        ...

    def update(self, record: DatasetRecord) -> str | Path:
        """Persist an updated dataset."""
        ...


class RelatedRecordQuery(Protocol):
    """Asset and processed-product reads shared by both backends."""

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load all assets associated with one dataset."""
        ...

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load all products associated with one dataset."""
        ...


class RelatedRecordWriter(Protocol):
    """Asset and processed-product mutations shared by both backends."""

    def save_asset(self, dataset_id: str, asset: Mapping[str, Any]) -> str | Path:
        """Persist one dataset asset."""
        ...

    def save_product(self, dataset_id: str, product: Mapping[str, Any]) -> str | Path:
        """Persist one processed product."""
        ...


class StacCatalog(Protocol):
    """STAC snapshot operations shared by filesystem and pgSTAC backends."""

    def save_collections(
        self, collections: Sequence[Mapping[str, Any]]
    ) -> Sequence[str | Path]:
        """Persist STAC collections in input order."""
        ...

    def save_item(self, item: Mapping[str, Any]) -> str | Path:
        """Persist one STAC item."""
        ...


class CatalogAudit(Protocol):
    """Catalog mutation history operations shared by both backends."""

    def write_event(
        self,
        event_type: str,
        dataset_id: str,
        payload: Mapping[str, Any],
        *,
        previous_state: Mapping[str, Any] | None = None,
        record_type: str = "dataset",
        record_id: str | None = None,
    ) -> None:
        """Persist one catalog lifecycle event."""
        ...


class CatalogBackend(Protocol):
    """Composition boundary used by catalog-agnostic ingestion workflows."""

    @property
    def dataset_queries(self) -> DatasetQuery:
        """Return the dataset query component."""
        ...

    @property
    def dataset_writes(self) -> DatasetWriter:
        """Return the dataset mutation component."""
        ...

    @property
    def related_record_queries(self) -> RelatedRecordQuery:
        """Return the asset and processed-product query component."""
        ...

    @property
    def related_record_writes(self) -> RelatedRecordWriter:
        """Return the asset and processed-product mutation component."""
        ...

    @property
    def stac(self) -> StacCatalog:
        """Return the STAC persistence component."""
        ...

    @property
    def audit(self) -> CatalogAudit:
        """Return the mutation audit component."""
        ...


class _LiveSpatialCatalogStore(Protocol):
    """Persistence operations required by the live spatial-loader commands."""

    def save_boundary(self, boundary: Mapping[str, Any]) -> str:
        """Persist one parsed boundary and return its live location."""
        ...

    def reconcile_boundary_taxonomy(
        self,
        boundaries: Sequence[Mapping[str, Any]],
    ) -> list[str]:
        """Remove same-name rows superseded by typed boundary records."""
        ...

    def save_sensor(self, sensor: Mapping[str, Any]) -> str:
        """Persist one parsed sensor and return its live location."""
        ...

    @property
    def gis_reference(self) -> Any:
        """Return the complete GIS reference archive persistence component."""
        ...


class _LiveCatalogBackend(CatalogBackend, _LiveSpatialCatalogStore, Protocol):
    """Combined component and spatial contract implemented by the live root."""


def live_catalog_store_from_settings(
    *,
    store_kind: str | None,
) -> _LiveCatalogBackend:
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
) -> CatalogBackend:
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
) -> CatalogBackend:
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
    "CatalogBackend",
    "catalog_store_from_config",
    "catalog_store_from_settings",
    "live_catalog_store_from_settings",
]
