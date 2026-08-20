"""Load validated datasets from the local filesystem catalog."""

from __future__ import annotations

from dataclasses import dataclass

from map.ingestion.dataset_contracts import DatasetRecord, validate_dataset_record
from map.ingestion.local_catalog_layout import LocalCatalogLayout
from scripts.json_helpers import load_json_object_if_exists, load_json_records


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
        """Load all registered datasets in stable dataset-ID order.

        Returns:
            Validated datasets, or an empty list before the catalog exists.
        """

        if not self.layout.datasets_dir.exists():
            return []
        return [
            validate_dataset_record(record)
            for record in load_json_records(self.layout.datasets_dir)
        ]


__all__ = ["LocalDatasetQuery"]
