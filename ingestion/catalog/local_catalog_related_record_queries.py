"""Load asset and processed-product records from the local catalog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ingestion.catalog.local_catalog_layout import LocalCatalogLayout
from ingestion.contracts.related_record_contracts import RelatedRecordKind
from common.io.json_helpers import load_json_records


@dataclass(frozen=True)
class LocalRelatedRecordQuery:
    """Load per-dataset related records under one local root.

    Attributes:
        layout: Directory contract locating the asset and product records.
    """

    layout: LocalCatalogLayout

    def load(
        self,
        dataset_id: str,
        *,
        kind: RelatedRecordKind,
    ) -> list[dict[str, Any]]:
        """Load every related record of one kind for a dataset.

        Args:
            dataset_id: Dataset whose related records should be loaded.
            kind: Asset or processed-product category to load.

        Returns:
            Selected record payloads in stable filename order.
        """

        return load_json_records(self.layout.related_records_dir(kind=kind) / dataset_id)


__all__ = ["LocalRelatedRecordQuery"]
