"""Schema initialization helpers for the live map catalog."""

from __future__ import annotations

from typing import Any


def initialize_live_catalog_schema(cursor: Any, schema: str) -> None:
    """Create live catalog schemas, tables, and indexes."""

    cursor.execute("create extension if not exists postgis")
    cursor.execute(f"create schema if not exists {schema}")
    cursor.execute(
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
        """
    )
    cursor.execute(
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
        """
    )
    cursor.execute(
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
        """
    )
    cursor.execute(
        f"""
        create table if not exists {schema}.map_catalog_review_queue (
            dataset_id text primary key,
            reasons jsonb not null,
            record jsonb not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )
    cursor.execute(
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
        """
    )
    cursor.execute(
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
        """
    )
    cursor.execute(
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
        """
    )
    cursor.execute(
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
        """
    )
    cursor.execute(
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
        """
    )
    cursor.execute(
        f"""
        alter table {schema}.map_catalog_sensors
        add column if not exists altitude_asl_m double precision
        """
    )
    cursor.execute(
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
        """
    )
    cursor.execute(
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
        """
    )
    cursor.execute(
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
        """
    )
    cursor.execute(
        f"""
        create index if not exists map_catalog_datasets_geom_idx
        on {schema}.map_catalog_datasets using gist (geom)
        """
    )
    cursor.execute(
        f"""
        create index if not exists map_catalog_boundaries_geom_idx
        on {schema}.map_catalog_boundaries using gist (geom)
        """
    )
    cursor.execute(
        f"""
        create index if not exists map_catalog_sensors_geom_idx
        on {schema}.map_catalog_sensors using gist (geom)
        """
    )
    cursor.execute(
        f"""
        create index if not exists map_catalog_sensors_dev_eui_idx
        on {schema}.map_catalog_sensors (dev_eui)
        """
    )
    cursor.execute(
        f"""
        create index if not exists map_catalog_gis_features_geom_idx
        on {schema}.map_catalog_gis_features using gist (geom)
        """
    )
    cursor.execute(
        f"""
        create index if not exists map_catalog_gis_features_name_idx
        on {schema}.map_catalog_gis_features (feature_name)
        """
    )
    cursor.execute(
        f"""
        create index if not exists map_catalog_capture_paths_geom_idx
        on {schema}.map_catalog_capture_paths using gist (geom)
        """
    )
    cursor.execute(
        f"""
        create index if not exists map_catalog_dataset_footprints_geom_idx
        on {schema}.map_catalog_dataset_footprints using gist (geom)
        """
    )
    cursor.execute(
        f"""
        create index if not exists map_catalog_audit_record_idx
        on {schema}.map_catalog_audit (record_type, record_id, created_at)
        """
    )
