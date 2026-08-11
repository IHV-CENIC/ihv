"""Load validated datasets from the local filesystem catalog."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from map.ingestion.dataset_contracts import DatasetRecord, validate_dataset_record
from scripts.json_helpers import load_json_object_if_exists, load_json_records


@dataclass(frozen=True)
class LocalDatasetQuery:
    """Load validated dataset lifecycle records under one local root.

    Attributes:
        root: Filesystem catalog root.
    """

    root: Path

    @property
    def datasets_dir(self) -> Path:
        """Return the local dataset catalog directory."""

        return self.root / "catalog" / "datasets"

    def load(self, dataset_id: str) -> DatasetRecord:
        """Load and validate a previously registered dataset.

        Args:
            dataset_id: Stable dataset identifier.

        Returns:
            Validated persisted dataset.

        Raises:
            FileNotFoundError: If the dataset has not been registered.
        """

        path = self.datasets_dir / f"{dataset_id}.json"
        payload = load_json_object_if_exists(path)
        if payload is None:
            raise FileNotFoundError(path)
        return validate_dataset_record(payload)

    def list(self) -> list[DatasetRecord]:
        """Load all registered datasets in stable dataset-ID order.

        Returns:
            Validated datasets, or an empty list before the catalog exists.
        """

        if not self.datasets_dir.exists():
            return []
        return [
            validate_dataset_record(record) for record in load_json_records(self.datasets_dir)
        ]


__all__ = ["LocalDatasetQuery"]
