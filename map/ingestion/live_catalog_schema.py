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
        create index if not exists map_catalog_audit_record_idx
        on {schema}.map_catalog_audit (record_type, record_id, created_at)
        """
    )
