"""Load asset and processed-product records from the live map catalog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from map.ingestion.live_catalog_record_queries import (
    load_related_records as _load_related_records,
)


@dataclass(frozen=True)
class LiveRelatedRecordQuery:
    """Load related catalog records through PostGIS.

    Attributes:
        connection: Open psycopg2-compatible connection.
        schema: Trusted live catalog schema name.
    """

    connection: Any
    schema: str

    def load_assets(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every asset associated with one dataset.

        Args:
            dataset_id: Dataset whose attached assets should be read.

        Returns:
            Asset records in stable database order.
        """

        return _load_related_records(
            self.connection,
            self.schema,
            "map_catalog_assets",
            dataset_id,
        )

    def load_products(self, dataset_id: str) -> list[dict[str, Any]]:
        """Load every processed product associated with one dataset.

        Args:
            dataset_id: Dataset whose processed products should be read.

        Returns:
            Product records in stable database order.
        """

        return _load_related_records(
            self.connection,
            self.schema,
            "map_catalog_products",
            dataset_id,
        )


__all__ = ["LiveRelatedRecordQuery"]
