"""Plan and apply the ordered PostGIS DDL for the live map catalog.

The plan is data-only and does not require a database connection, so tests can inspect it
directly. ``initialize_live_catalog_schema`` submits its statements in their declared order
inside the caller's transaction.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LiveCatalogSchemaPlan:
    """Contain ordered catalog object and index definitions.

    Object statements include the PostGIS extension, target schema, tables, and additive
    column migrations. Index statements run only after every referenced relation exists.

    Attributes:
        object_statements: Ordered extension, schema, table, and migration DDL.
        index_statements: Ordered index DDL for initialized catalog relations.
    """

    object_statements: tuple[str, ...]
    index_statements: tuple[str, ...]

    @property
    def statements(self) -> tuple[str, ...]:
        """Return every DDL statement in execution order.

        Returns:
            Object definitions followed by index definitions.
        """

        return (*self.object_statements, *self.index_statements)


def build_live_catalog_schema_plan(schema: str) -> LiveCatalogSchemaPlan:
    """Build the complete idempotent DDL plan for one trusted schema name.

    Args:
        schema: Trusted PostGIS schema containing the live catalog.

    Returns:
        Immutable object and index statements in required execution order.
    """

    object_statements = (
        "create extension if not exists postgis",
        f"create schema if not exists {schema}",
        f"""
        create table if not exists {schema}.map_catalog_datasets (
            dataset_id text primary key,
            asset_class text not null,
            modality text not null,
            block_id text,
            capture_start timestamptz,
            capture_end timestamptz,
            processing_state text not null,
            storage_uri text not null,
            bbox jsonb,
            record jsonb not null,
            geom geometry(Geometry, 4326),
            capture_path geometry(LineString, 4326),
            footprint geometry(Geometry, 4326),
            created_at timestamptz not null,
            updated_at timestamptz not null,
            processed_date timestamptz not null
        )
        """,
        f"""
        create table if not exists {schema}.map_catalog_assets (
            dataset_id text not null,
            asset_id text not null,
            role text not null,
            asset_uri text not null,
            record jsonb not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            primary key (dataset_id, asset_id)
        )
        """,
        f"""
        create table if not exists {schema}.map_catalog_products (
            dataset_id text not null,
            product_name text not null,
            asset_uri text,
            record jsonb not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            primary key (dataset_id, product_name)
        )
        """,
        f"""
        create table if not exists {schema}.map_catalog_review_queue (
            dataset_id text primary key,
            reasons jsonb not null,
            record jsonb not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """,
        f"""
        create table if not exists {schema}.map_catalog_boundaries (
            boundary_id text primary key,
            boundary_type text not null,
            boundary_name text not null,
            source_uri text not null,
            bbox jsonb,
            record jsonb not null,
            geom geometry(Geometry, 4326) not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """,
        f"""
        create table if not exists {schema}.map_catalog_sensors (
            sensor_id text primary key,
            sensor_name text not null,
            block_id text,
            dev_eui text,
            source_uri text not null,
            coordinate_source text not null,
            altitude_asl_m double precision,
            record jsonb not null,
            geom geometry(Point, 4326) not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """,
        f"""
        create table if not exists {schema}.map_catalog_gis_archives (
            archive_id text primary key,
            archive_name text not null,
            source_uri text not null,
            sha256 text not null,
            byte_size bigint not null,
            entry_count integer not null,
            record jsonb not null,
            archive_payload bytea not null,
            kml_payload bytea not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """,
        f"""
        create table if not exists {schema}.map_catalog_gis_features (
            archive_id text not null references {schema}.map_catalog_gis_archives(archive_id)
                on delete cascade,
            feature_id text not null,
            feature_kind text not null,
            feature_name text,
            container_path text[] not null,
            style_url text,
            description text,
            record jsonb not null,
            geom geometry(GeometryZ, 4326),
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            primary key (archive_id, feature_id)
        )
        """,
        f"""
        create table if not exists {schema}.map_catalog_gis_resources (
            archive_id text not null references {schema}.map_catalog_gis_archives(archive_id)
                on delete cascade,
            resource_path text not null,
            media_type text not null,
            sha256 text not null,
            byte_size bigint not null,
            record jsonb not null,
            payload bytea not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            primary key (archive_id, resource_path)
        )
        """,
        f"""
        alter table {schema}.map_catalog_sensors
        add column if not exists altitude_asl_m double precision
        """,
        f"""
        create table if not exists {schema}.map_catalog_capture_paths (
            dataset_id text primary key,
            block_id text,
            source_uri text not null,
            bbox jsonb,
            record jsonb not null,
            geom geometry(LineString, 4326) not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """,
        f"""
        create table if not exists {schema}.map_catalog_dataset_footprints (
            dataset_id text primary key,
            block_id text,
            source_uri text not null,
            bbox jsonb,
            record jsonb not null,
            geom geometry(Geometry, 4326) not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """,
        f"""
        create table if not exists {schema}.map_catalog_probe_depths (
            dev_eui text not null check (dev_eui ~ '^[0-9a-f]{{16}}$'),
            probe_channel smallint not null check (probe_channel between 0 and 4),
            effective_from timestamptz not null check (effective_from < 'infinity'),
            depth_cm double precision not null
                check (depth_cm > 0 and depth_cm < 'infinity'),
            source_uri text not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            primary key (dev_eui, probe_channel, effective_from)
        )
        """,
        f"""
        create table if not exists {schema}.map_catalog_audit (
            audit_id bigserial primary key,
            record_type text not null,
            record_id text not null,
            action text not null,
            source text not null,
            previous_state jsonb,
            new_state jsonb not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """,
    )
    index_statements = (
        f"""
        create index if not exists map_catalog_datasets_geom_idx
        on {schema}.map_catalog_datasets using gist (geom)
        """,
        f"""
        create index if not exists map_catalog_boundaries_geom_idx
        on {schema}.map_catalog_boundaries using gist (geom)
        """,
        f"""
        create index if not exists map_catalog_sensors_geom_idx
        on {schema}.map_catalog_sensors using gist (geom)
        """,
        f"""
        create index if not exists map_catalog_sensors_dev_eui_idx
        on {schema}.map_catalog_sensors (dev_eui)
        """,
        f"""
        create index if not exists map_catalog_gis_features_geom_idx
        on {schema}.map_catalog_gis_features using gist (geom)
        """,
        f"""
        create index if not exists map_catalog_gis_features_name_idx
        on {schema}.map_catalog_gis_features (feature_name)
        """,
        f"""
        create index if not exists map_catalog_capture_paths_geom_idx
        on {schema}.map_catalog_capture_paths using gist (geom)
        """,
        f"""
        create index if not exists map_catalog_dataset_footprints_geom_idx
        on {schema}.map_catalog_dataset_footprints using gist (geom)
        """,
        f"""
        create index if not exists map_catalog_audit_record_idx
        on {schema}.map_catalog_audit (record_type, record_id, created_at)
        """,
    )
    return LiveCatalogSchemaPlan(
        object_statements=object_statements,
        index_statements=index_statements,
    )


def initialize_live_catalog_schema(cursor: Any, schema: str) -> None:
    """Create live catalog objects and indexes in their required order.

    Args:
        cursor: Open DB-API cursor used by the caller's initialization transaction.
        schema: Trusted PostGIS schema containing the live catalog.
    """

    for statement in build_live_catalog_schema_plan(schema).statements:
        cursor.execute(statement)


__all__ = [
    "LiveCatalogSchemaPlan",
    "build_live_catalog_schema_plan",
    "initialize_live_catalog_schema",
]
