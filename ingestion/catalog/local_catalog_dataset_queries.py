"""Load validated datasets from the local filesystem catalog."""

from __future__ import annotations

from dataclasses import dataclass

from ingestion.catalog.dataset_contracts import DatasetRecord, validate_dataset_record
from ingestion.catalog.local_catalog_layout import LocalCatalogLayout
from common.io.json_helpers import load_json_object_if_exists, load_json_records


@dataclass(frozen=True)
class LocalDatasetQuery:
    """Load validated dataset lifecycle records under one local root.

    Attributes:
        layout: Directory contract locating the dataset records.
    """

    layout: LocalCatalogLayout

    def load(self, dataset_id: str) -> DatasetRecord:
        """Load and validate a previously registered dataset.

        Args:
            dataset_id: Stable dataset identifier.

        Returns:
            Validated persisted dataset.

        Raises:
            FileNotFoundError: If the dataset has not been registered.
        """

        path = self.layout.datasets_dir / f"{dataset_id}.json"
        payload = load_json_object_if_exists(path)
        if payload is None:
            raise FileNotFoundError(path)
        return validate_dataset_record(payload)

    def list(self) -> list[DatasetRecord]:
        """Load registered datasets in stable order through the shared JSON loader.

        Returns:
            Validated datasets, or an empty list before the catalog exists.
        """

        return [
            validate_dataset_record(record)
            for record in load_json_records(self.layout.datasets_dir)
        ]


__all__ = ["LocalDatasetQuery"]
