"""Persist and load local dataset assets and processed products."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.catalog_audit import LocalCatalogAudit
from scripts.json_helpers import load_json_object_if_exists, load_json_records, write_json


@dataclass(frozen=True)
class LocalRelatedRecordCatalog:
    """Persist and load per-dataset assets and processed products.

    Attributes:
        root: Filesystem catalog root.
        audit: Direct audit owner for related-record mutations.
    """

    root: Path
    audit: LocalCatalogAudit

    @property
    def assets_dir(self) -> Path:
        """Return the local per-dataset asset metadata directory."""

        return self.root / "catalog" / "assets"

    @property
    def products_dir(self) -> Path:
        """Return the local processed-product metadata directory."""

        return self.root / "catalog" / "products"

    def save_asset(self, dataset_id: str, asset: Mapping[str, Any]) -> Path:
        """Persist one dataset asset and append its audit event.

        Args:
            dataset_id: Dataset that owns the asset.
            asset: Asset payload containing ``asset_id``.

        Returns:
            Path to the persisted asset JSON file.
        """

        asset_id = str(asset["asset_id"])
        path = self.assets_dir / dataset_id / f"{asset_id}.json"
        payload = dict(asset)
        previous = load_json_object_if_exists(path)
        write_json(path, payload, create_parents=True, sort_keys=True)
        self.audit.write_event(
            "asset_attached",
            dataset_id,
            payload,
            previous_state=previous,
            record_type="asset",
            record_id=f"{dataset_id}/{asset_id}",
        )
        return path

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every asset associated with one dataset.

        Args:
            dataset_id: Dataset whose assets should be loaded.

        Returns:
            Asset payloads in stable filename order.
        """

        return load_json_records(self.assets_dir / dataset_id)

    def save_product(self, dataset_id: str, product: Mapping[str, Any]) -> Path:
        """Persist one processed product and append its audit event.

        Args:
            dataset_id: Dataset that owns the product.
            product: Product payload containing ``product_name``.

        Returns:
            Path to the persisted product JSON file.
        """

        product_name = str(product["product_name"])
        path = self.products_dir / dataset_id / f"{product_name}.json"
        payload = dict(product)
        previous = load_json_object_if_exists(path)
        write_json(path, payload, create_parents=True, sort_keys=True)
        self.audit.write_event(
            "asset_processed",
            dataset_id,
            payload,
            previous_state=previous,
            record_type="product",
            record_id=f"{dataset_id}/{product_name}",
        )
        return path

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every processed product associated with one dataset.

        Args:
            dataset_id: Dataset whose products should be loaded.

        Returns:
            Product payloads in stable filename order.
        """

        return load_json_records(self.products_dir / dataset_id)


__all__ = ["LocalRelatedRecordCatalog"]
