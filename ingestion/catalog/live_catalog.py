"""Compose focused PostGIS and pgSTAC persistence owners for live ingestion.

The root adapter owns connection lifecycle, schema initialization, and live-only spatial
records. Dataset and related-record queries and writes, STAC persistence, and audit writes are
exposed through direct component owners.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Mapping, Sequence

from ingestion.catalog.live_catalog_audit import LiveCatalogAudit
from ingestion.catalog.live_catalog_dataset_queries import LiveDatasetQuery
from ingestion.catalog.live_catalog_dataset_writes import LiveDatasetWriter
from ingestion.catalog.live_catalog_gis_reference import LiveGisReferenceCatalog
from ingestion.catalog.live_catalog_probe_depths import sync_probe_depths
from ingestion.catalog.live_catalog_related_record_queries import LiveRelatedRecordQuery
from ingestion.catalog.live_catalog_related_record_writes import LiveRelatedRecordWriter
from ingestion.catalog.live_catalog_schema import (
    initialize_live_catalog_schema as _initialize_live_catalog_schema,
)
from ingestion.catalog.live_catalog_spatial import (
    reconcile_boundary_taxonomy as _reconcile_boundary_taxonomy,
    upsert_spatial_record as _upsert_spatial_record,
)
from ingestion.catalog.live_catalog_stac import LiveStacCatalog
from k8s.runtime.incluster_runtime import require_incluster_runtime

if TYPE_CHECKING:
    from sensors.inventory.probe_depths import ProbeDepths


def _connect(**kwargs: Any) -> Any:
    """Open a psycopg2 connection only when live persistence is selected.

    Args:
        **kwargs: Connection settings forwarded to ``psycopg2.connect``.

    Returns:
        Open psycopg2-compatible connection.
    """

    import psycopg2

    return psycopg2.connect(**kwargs)


@dataclass(frozen=True)
class LiveCatalogStore:
    """Compose connection-bound live catalog persistence components.

    Attributes:
        connection: Open psycopg2-compatible catalog connection.
        schema: Trusted PostGIS schema containing map catalog tables.
    """

    connection: Any
    schema: str = "gis"

    @classmethod
    def from_env(cls) -> "LiveCatalogStore":
        """Create a live catalog root from canonical ``POSTGRES_*`` settings.

        Returns:
            Connected live catalog composition root.
        """

        require_incluster_runtime("live map catalog persistence")
        return cls(
            _connect(
                host=os.environ.get(
                    "POSTGRES_HOST", "map-postgis.ihv-cenic.svc.cluster.local"
                ),
                port=int(os.environ.get("POSTGRES_PORT", "5432")),
                dbname=os.environ.get("POSTGRES_DB"),
                user=os.environ.get("POSTGRES_USER"),
                password=os.environ.get("POSTGRES_PASSWORD"),
            )
        )

    def close(self) -> None:
        """Close the process-owned database connection."""

        self.connection.close()

    def initialize(self) -> None:
        """Create live catalog tables and indexes when absent."""

        with self.connection, self.connection.cursor() as cursor:
            _initialize_live_catalog_schema(cursor, self.schema)

    @property
    def audit(self) -> LiveCatalogAudit:
        """Bind live catalog audit persistence to this connection.

        Returns:
            Live audit component for the caller's immediate operation.
        """

        return LiveCatalogAudit(self.connection, self.schema)

    @property
    def dataset_queries(self) -> LiveDatasetQuery:
        """Bind live dataset reads to this connection.

        Returns:
            Live dataset query component for the caller's immediate operation.
        """

        return LiveDatasetQuery(self.connection, self.schema)

    @property
    def dataset_writes(self) -> LiveDatasetWriter:
        """Bind audited live dataset mutations to this connection.

        Returns:
            Live dataset write component for the caller's immediate operation.
        """

        return LiveDatasetWriter(self.connection, self.schema)

    @property
    def related_record_queries(self) -> LiveRelatedRecordQuery:
        """Bind live asset and product reads to this connection.

        Returns:
            Live related-record query component for the caller's immediate operation.
        """

        return LiveRelatedRecordQuery(self.connection, self.schema)

    @property
    def related_record_writes(self) -> LiveRelatedRecordWriter:
        """Bind audited live asset and product mutations to this connection.

        Returns:
            Live related-record write component for the caller's immediate operation.
        """

        return LiveRelatedRecordWriter(self.connection, self.schema)

    @property
    def gis_reference(self) -> LiveGisReferenceCatalog:
        """Bind complete GIS archive persistence to this connection.

        Returns:
            Live GIS reference component for an atomic archive migration.
        """

        return LiveGisReferenceCatalog(self.connection, self.schema)

    @property
    def stac(self) -> LiveStacCatalog:
        """Bind pgSTAC persistence to this connection.

        Returns:
            Live STAC component for the caller's immediate operation.
        """

        return LiveStacCatalog(self.connection, self.schema)

    def save_boundary(self, boundary: Mapping[str, Any]) -> str:
        """Upsert one live typed boundary and its audit record.

        Args:
            boundary: Parsed boundary payload containing a stable identifier and geometry.

        Returns:
            Stable Postgres-style boundary URI.
        """

        return _upsert_spatial_record(
            self.connection,
            self.schema,
            boundary,
            kind="boundary",
        )

    def reconcile_boundary_taxonomy(
        self,
        boundaries: Sequence[Mapping[str, Any]],
    ) -> list[str]:
        """Remove superseded same-name rows left by the former one-type import.

        Args:
            boundaries: Current typed boundary records.

        Returns:
            Removed boundary IDs in database traversal order.
        """

        return _reconcile_boundary_taxonomy(self.connection, self.schema, boundaries)

    def save_sensor(self, sensor: Mapping[str, Any]) -> str:
        """Upsert one live sensor location and its audit record.

        Args:
            sensor: Parsed sensor payload containing a stable identifier and point geometry.

        Returns:
            Stable Postgres-style sensor URI.
        """

        return _upsert_spatial_record(
            self.connection,
            self.schema,
            sensor,
            kind="sensor",
        )

    def save_probe_depths(self, depths: ProbeDepths, *, source_uri: str) -> dict[str, Any]:
        """Insert new probe depth changes and update changed depths, with audit rows.

        Rows that only the catalog has stay, and the result lists them.

        Args:
            depths: Validated probe depth record.
            source_uri: Name of the depth record, stored on each written row.

        Returns:
            Inserted, updated, and unchanged counts, and the catalog-only row identities.
        """

        return sync_probe_depths(self.connection, self.schema, depths, source_uri=source_uri)


__all__ = ["LiveCatalogStore"]
