"""Load asset and processed-product records from the live map catalog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ingestion.catalog.live_catalog_record_queries import (
    load_related_records as _load_related_records,
)
from ingestion.contracts.related_record_contracts import RelatedRecordKind, related_record_spec


@dataclass(frozen=True)
class LiveRelatedRecordQuery:
    """Load related catalog records through PostGIS.

    Attributes:
        connection: Open psycopg2-compatible connection.
        schema: Trusted live catalog schema name.
    """

    connection: Any
    schema: str

    def load(
        self,
        dataset_id: str,
        *,
        kind: RelatedRecordKind,
    ) -> list[dict[str, Any]]:
        """Load every related record of one kind for a dataset.

        Args:
            dataset_id: Dataset whose related records should be read.
            kind: Asset or processed-product category to load.

        Returns:
            Selected records in stable database order.
        """

        return _load_related_records(
            self.connection,
            self.schema,
            related_record_spec(kind).table_name,
            dataset_id,
        )


__all__ = ["LiveRelatedRecordQuery"]
