"""Load asset and processed-product records from the local catalog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from map.ingestion.local_catalog_layout import LocalCatalogLayout
from scripts.json_helpers import load_json_records


@dataclass(frozen=True)
class LocalRelatedRecordQuery:
    """Load per-dataset related records under one local root.

    Attributes:
        layout: Directory contract locating the asset and product records.
    """

    layout: LocalCatalogLayout

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every asset associated with one dataset.

        Args:
            dataset_id: Dataset whose assets should be loaded.

        Returns:
            Asset payloads in stable filename order.
        """

        return load_json_records(self.layout.assets_dir / dataset_id)

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every processed product associated with one dataset.

        Args:
            dataset_id: Dataset whose products should be loaded.

        Returns:
            Product payloads in stable filename order.
        """

        return load_json_records(self.layout.products_dir / dataset_id)


__all__ = ["LocalRelatedRecordQuery"]
