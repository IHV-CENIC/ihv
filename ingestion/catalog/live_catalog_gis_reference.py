"""Persist complete GIS reference archives and their normalized PostGIS projections."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from ingestion.spatial.gis_reference_archive import GisReferenceArchive, archive_summary
from ingestion.catalog.live_catalog_audit import write_audit as _write_audit
from common.postgres.json_adapter import json_adapter as _json_adapter


@dataclass(frozen=True)
class LiveGisReferenceCatalog:
    """Connection-bound persistence for one canonical GIS archive snapshot."""

    connection: Any
    schema: str

    def save(self, archive: GisReferenceArchive) -> str:
        """Atomically replace one archive's projections and record content parity."""

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"select record from {self.schema}.map_catalog_gis_archives "
                "where archive_id = %s",
                (archive.archive_id,),
            )
            row = cursor.fetchone()
            previous = dict(row[0]) if row else None
            cursor.execute(
                f"""
                insert into {self.schema}.map_catalog_gis_archives (
                    archive_id, archive_name, source_uri, sha256, byte_size,
                    entry_count, record, archive_payload, kml_payload, created_at, updated_at
                )
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, now(), now())
                on conflict (archive_id) do update set
                    archive_name = excluded.archive_name,
                    source_uri = excluded.source_uri,
                    sha256 = excluded.sha256,
                    byte_size = excluded.byte_size,
                    entry_count = excluded.entry_count,
                    record = excluded.record,
                    archive_payload = excluded.archive_payload,
                    kml_payload = excluded.kml_payload,
                    updated_at = now()
                """,
                (
                    archive.archive_id,
                    str(archive.record.get("document_name") or archive.archive_id),
                    archive.source_uri,
                    archive.sha256,
                    len(archive.archive_payload),
                    int(archive.record["entry_count"]),
                    _json_adapter(archive.record),
                    archive.archive_payload,
                    archive.kml_payload,
                ),
            )
            cursor.execute(
                f"delete from {self.schema}.map_catalog_gis_features where archive_id = %s",
                (archive.archive_id,),
            )
            cursor.execute(
                f"delete from {self.schema}.map_catalog_gis_resources where archive_id = %s",
                (archive.archive_id,),
            )
            for feature in archive.features:
                _insert_feature(cursor, self.schema, feature)
            for resource in archive.resources:
                _insert_resource(cursor, self.schema, resource)
            _write_audit(
                cursor,
                self.schema,
                "gis_reference_archive",
                archive.archive_id,
                "gis_reference_migrated" if previous is None else "gis_reference_updated",
                archive_summary(archive),
                previous,
            )
        return f"postgresql://{self.schema}.map_catalog_gis_archives/{archive.archive_id}"


def _insert_feature(cursor: Any, schema: str, feature: dict[str, Any]) -> None:
    """Insert one catalog GIS feature with its geometry.

    Args:
        cursor: Open cursor inside the caller's transaction.
        schema: Catalog schema name.
        feature: Feature record, including its geometry.
    """

    geometry = feature.get("geometry")
    cursor.execute(
        f"""
        insert into {schema}.map_catalog_gis_features (
            archive_id, feature_id, feature_kind, feature_name, container_path,
            style_url, description, record, geom, created_at, updated_at
        )
        values (
            %s, %s, %s, %s, %s, %s, %s, %s,
            case when %s is null then null else
                ST_Force3D(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))
            end,
            now(), now()
        )
        """,
        (
            feature["archive_id"],
            feature["feature_id"],
            feature["feature_kind"],
            feature.get("feature_name"),
            feature["container_path"],
            feature.get("style_url"),
            feature.get("description"),
            _json_adapter(feature),
            json.dumps(geometry, sort_keys=True) if geometry is not None else None,
            json.dumps(geometry, sort_keys=True) if geometry is not None else None,
        ),
    )


def _insert_resource(cursor: Any, schema: str, resource: dict[str, Any]) -> None:
    """Insert one catalog GIS resource and its payload.

    The payload is stored in its own column and left out of the record column, so the
    record stays small enough to query.

    Args:
        cursor: Open cursor inside the caller's transaction.
        schema: Catalog schema name.
        resource: Resource record, including its payload.
    """

    record = {key: value for key, value in resource.items() if key != "payload"}
    cursor.execute(
        f"""
        insert into {schema}.map_catalog_gis_resources (
            archive_id, resource_path, media_type, sha256, byte_size,
            record, payload, created_at, updated_at
        )
        values (%s, %s, %s, %s, %s, %s, %s, now(), now())
        """,
        (
            resource["archive_id"],
            resource["resource_path"],
            resource["media_type"],
            resource["sha256"],
            resource["byte_size"],
            _json_adapter(record),
            resource["payload"],
        ),
    )


__all__ = ["LiveGisReferenceCatalog"]
