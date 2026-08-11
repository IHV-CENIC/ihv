"""Load asset and processed-product records from the local catalog."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.json_helpers import load_json_records


@dataclass(frozen=True)
class LocalRelatedRecordQuery:
    """Load per-dataset related records under one local root.

    Attributes:
        root: Filesystem catalog root.
    """

    root: Path

    @property
    def assets_dir(self) -> Path:
        """Return the local per-dataset asset metadata directory."""

        return self.root / "catalog" / "assets"

    @property
    def products_dir(self) -> Path:
        """Return the local processed-product metadata directory."""

        return self.root / "catalog" / "products"

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every asset associated with one dataset.

        Args:
            dataset_id: Dataset whose assets should be loaded.

        Returns:
            Asset payloads in stable filename order.
        """

        return load_json_records(self.assets_dir / dataset_id)

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every processed product associated with one dataset.

        Args:
            dataset_id: Dataset whose products should be loaded.

        Returns:
            Product payloads in stable filename order.
        """

        return load_json_records(self.products_dir / dataset_id)


__all__ = ["LocalRelatedRecordQuery"]
