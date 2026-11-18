"""Compose focused filesystem persistence owners for local map ingestion.

The root object owns only the configured catalog path. Dataset and related-record queries and
writes, STAC snapshots, and mutation history are accessed through direct component owners.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ingestion.catalog.catalog_audit import LocalCatalogAudit
from ingestion.catalog.local_catalog_dataset_queries import LocalDatasetQuery
from ingestion.catalog.local_catalog_layout import LocalCatalogLayout
from ingestion.catalog.local_catalog_dataset_writes import LocalDatasetWriter
from ingestion.catalog.local_catalog_related_record_queries import LocalRelatedRecordQuery
from ingestion.catalog.local_catalog_related_record_writes import LocalRelatedRecordWriter
from ingestion.catalog.local_catalog_stac import LocalStacCatalog


@dataclass(frozen=True)
class CatalogStore:
    """Compose filesystem-backed catalog components under one local root.

    The local store keeps JSON persistence suitable for tests and report-local development.
    Callers select the direct component matching the operation instead of routing every
    catalog concern through this composition root.

    Attributes:
        root: Filesystem root containing catalog, review, and log directories.
    """

    root: Path

    @classmethod
    def from_path(cls, path: str | Path) -> "CatalogStore":
        """Create a local catalog composition root.

        Args:
            path: Filesystem root for all local catalog components.

        Returns:
            Local catalog rooted at ``path``.
        """

        return cls(Path(path))

    @property
    def layout(self) -> LocalCatalogLayout:
        """Bind the on-disk record layout to this root.

        Returns:
            Directory contract every component of this store resolves paths through.
        """

        return LocalCatalogLayout(self.root)

    @property
    def audit(self) -> LocalCatalogAudit:
        """Bind the catalog event and audit owner to this root.

        Returns:
            Filesystem audit component for the caller's immediate operation.
        """

        return LocalCatalogAudit(self.layout)

    @property
    def dataset_queries(self) -> LocalDatasetQuery:
        """Bind validated dataset reads to this root.

        Returns:
            Local dataset query component for the caller's immediate operation.
        """

        return LocalDatasetQuery(self.layout)

    @property
    def dataset_writes(self) -> LocalDatasetWriter:
        """Bind audited dataset and review mutations to this root.

        Returns:
            Local dataset write component sharing this catalog's audit owner.
        """

        return LocalDatasetWriter(self.layout, self.audit)

    @property
    def related_record_queries(self) -> LocalRelatedRecordQuery:
        """Bind asset and processed-product reads to this root.

        Returns:
            Local related-record query component for the caller's immediate operation.
        """

        return LocalRelatedRecordQuery(self.layout)

    @property
    def related_record_writes(self) -> LocalRelatedRecordWriter:
        """Bind audited asset and processed-product mutations to this root.

        Returns:
            Local related-record write component sharing this catalog's audit owner.
        """

        return LocalRelatedRecordWriter(self.layout, self.audit)

    @property
    def stac(self) -> LocalStacCatalog:
        """Bind local STAC snapshot persistence to this root.

        Returns:
            Local STAC component sharing this catalog's audit owner.
        """

        return LocalStacCatalog(self.layout, self.audit)


__all__ = ["CatalogStore"]
