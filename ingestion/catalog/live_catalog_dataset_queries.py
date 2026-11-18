"""Load validated dataset records from the live map catalog."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ingestion.catalog.dataset_contracts import (
    DatasetRecord as _DatasetRecord,
    validate_dataset_record as _validate_dataset_record,
)


@dataclass(frozen=True)
class LiveDatasetQuery:
    """Load validated dataset lifecycle records through PostGIS.

    Attributes:
        connection: Open psycopg2-compatible connection.
        schema: Trusted live catalog schema name.
    """

    connection: Any
    schema: str

    def load(self, dataset_id: str) -> _DatasetRecord:
        """Load one validated dataset from the live catalog.

        Args:
            dataset_id: Stable dataset identifier.

        Returns:
            Validated persisted dataset.

        Raises:
            FileNotFoundError: If no matching live dataset exists.
        """

        with self.connection.cursor() as cursor:
            cursor.execute(
                f"select record from {self.schema}.map_catalog_datasets where dataset_id = %s",
                (dataset_id,),
            )
            row = cursor.fetchone()
        if row is None:
            raise FileNotFoundError(dataset_id)
        return _validate_dataset_record(row[0])

    def list(self) -> list[_DatasetRecord]:
        """Load every live dataset in stable dataset-ID order.

        Returns:
            Validated live catalog datasets.
        """

        with self.connection.cursor() as cursor:
            cursor.execute(
                f"select record from {self.schema}.map_catalog_datasets order by dataset_id"
            )
            rows = cursor.fetchall()
        return [_validate_dataset_record(row[0]) for row in rows]


__all__ = ["LiveDatasetQuery"]
