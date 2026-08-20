"""Persist audited asset and processed-product records in the local catalog."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.catalog_audit import LocalCatalogAudit
from map.ingestion.local_catalog_layout import LocalCatalogLayout


@dataclass(frozen=True)
class LocalRelatedRecordWriter:
    """Persist audited per-dataset related records under one local root.

    Attributes:
        layout: Directory contract locating the asset and product records.
        audit: Direct audit owner for related-record mutations.
    """

    layout: LocalCatalogLayout
    audit: LocalCatalogAudit

    def save_asset(self, dataset_id: str, asset: Mapping[str, Any]) -> Path:
        """Persist one dataset asset and append its audit event.

        Args:
            dataset_id: Dataset that owns the asset.
            asset: Asset payload containing ``asset_id``.

        Returns:
            Path to the persisted asset JSON file.
        """

        asset_id = str(asset["asset_id"])
        return self.audit.write_event_json(
            self.layout.assets_dir / dataset_id / f"{asset_id}.json",
            asset,
            event_type="asset_attached",
            dataset_id=dataset_id,
            record_type="asset",
            record_id=f"{dataset_id}/{asset_id}",
        )

    def save_product(self, dataset_id: str, product: Mapping[str, Any]) -> Path:
        """Persist one processed product and append its audit event.

        Args:
            dataset_id: Dataset that owns the product.
            product: Product payload containing ``product_name``.

        Returns:
            Path to the persisted product JSON file.
        """

        product_name = str(product["product_name"])
        return self.audit.write_event_json(
            self.layout.products_dir / dataset_id / f"{product_name}.json",
            product,
            event_type="asset_processed",
            dataset_id=dataset_id,
            record_type="product",
            record_id=f"{dataset_id}/{product_name}",
        )


__all__ = ["LocalRelatedRecordWriter"]
