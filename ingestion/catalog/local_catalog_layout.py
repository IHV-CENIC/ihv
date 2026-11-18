"""Own every path in the local catalog's on-disk record layout.

Query, write, STAC, audit, and reporting owners all resolve their directories through this
contract so the filesystem layout has one definition. Without it a layout change has to be
repeated in each owner, and a missed edit makes reads and writes silently disagree.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ingestion.contracts.related_record_contracts import RelatedRecordKind, related_record_spec


@dataclass(frozen=True)
class LocalCatalogLayout:
    """Resolve local catalog record, log, and history directories under one root.

    Attributes:
        root: Filesystem catalog root containing every record directory.
    """

    root: Path

    @property
    def datasets_dir(self) -> Path:
        """Return the validated dataset record directory."""

        return self.root / "catalog" / "datasets"

    @property
    def review_dir(self) -> Path:
        """Return the operator review-queue directory."""

        return self.root / "review_queue"

    def related_records_dir(self, *, kind: RelatedRecordKind) -> Path:
        """Return the per-dataset directory for one related-record kind.

        Args:
            kind: Asset or processed-product category to locate.

        Returns:
            Directory containing records of the selected kind.
        """

        return self.root / "catalog" / related_record_spec(kind).directory_name

    @property
    def stac_collections_dir(self) -> Path:
        """Return the STAC collection snapshot directory."""

        return self.root / "catalog" / "stac" / "collections"

    @property
    def stac_items_dir(self) -> Path:
        """Return the STAC item snapshot directory."""

        return self.root / "catalog" / "stac" / "items"

    @property
    def history_dir(self) -> Path:
        """Return the per-record catalog history directory."""

        return self.root / "catalog" / "history"

    @property
    def event_log_path(self) -> Path:
        """Return the ingestion JSONL event log path."""

        return self.root / "logs" / "ingestion_events.jsonl"

    @property
    def audit_log_path(self) -> Path:
        """Return the catalog-wide audit JSONL path."""

        return self.root / "logs" / "catalog_audit.jsonl"


__all__ = ["LocalCatalogLayout"]
