"""Persist audited asset and processed-product records in the local catalog."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from ingestion.catalog.catalog_audit import LocalCatalogAudit
from ingestion.catalog.local_catalog_layout import LocalCatalogLayout
from ingestion.contracts.related_record_contracts import RelatedRecordKind, related_record_spec


@dataclass(frozen=True)
class LocalRelatedRecordWriter:
    """Persist audited per-dataset related records under one local root.

    Attributes:
        layout: Directory contract locating the asset and product records.
        audit: Direct audit owner for related-record mutations.
    """

    layout: LocalCatalogLayout
    audit: LocalCatalogAudit

    def save(
        self,
        dataset_id: str,
        record: Mapping[str, Any],
        *,
        kind: RelatedRecordKind,
    ) -> Path:
        """Persist one related record and append its kind-specific audit event.

        Args:
            dataset_id: Dataset that owns the related record.
            record: Related-record payload containing its kind-specific identifier.
            kind: Asset or processed-product category to persist.

        Returns:
            Path to the persisted related-record JSON file.
        """

        spec = related_record_spec(kind)
        record_id = str(record[spec.identifier_field])
        return self.audit.write_event_json(
            self.layout.related_records_dir(kind=kind) / dataset_id / f"{record_id}.json",
            record,
            event_type=spec.audit_action,
            dataset_id=dataset_id,
            record_type=spec.kind,
            record_id=f"{dataset_id}/{record_id}",
        )


__all__ = ["LocalRelatedRecordWriter"]
