"""PostGIS schema for protected field sessions, events, media, and jobs."""

from __future__ import annotations

from typing import Any


def initialize_field_capture_schema(cursor: Any, schema: str = "gis") -> None:
    """Create additive field-capture tables and spatial indexes."""

    cursor.execute("create extension if not exists postgis")
    cursor.execute(f"create schema if not exists {schema}")
    cursor.execute(
        f"""
        create table if not exists {schema}.field_capture_sessions (
            session_id uuid primary key,
            owner_id text not null,
            status text not null check (status in ('active', 'closed')),
            started_at timestamptz not null,
            ended_at timestamptz,
            record jsonb not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )
    cursor.execute(
        f"""
        create table if not exists {schema}.field_capture_track_points (
            track_point_id uuid primary key,
            session_id uuid not null references {schema}.field_capture_sessions(session_id),
            owner_id text not null,
            observed_at timestamptz not null,
            accuracy_meters double precision,
            altitude_meters double precision,
            heading_degrees double precision,
            speed_mps double precision,
            record jsonb not null,
            geom geometry(Point, 4326) not null,
            created_at timestamptz not null default now()
        )
        """
    )
    cursor.execute(
        f"""
        create table if not exists {schema}.field_capture_events (
            event_id uuid primary key,
            session_id uuid references {schema}.field_capture_sessions(session_id),
            owner_id text not null,
            event_type text not null check (event_type in ('note', 'scout_observation')),
            severity text not null check (
                severity in ('info', 'low', 'medium', 'high', 'critical')
            ),
            visibility text not null default 'private'
                check (visibility in ('private', 'public')),
            observed_at timestamptz not null,
            text text not null,
            record jsonb not null,
            geom geometry(Point, 4326) not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )
    cursor.execute(
        f"""
        alter table {schema}.field_capture_events
        add column if not exists visibility text not null default 'private'
        check (visibility in ('private', 'public'))
        """
    )
    cursor.execute(
        f"""
        create table if not exists {schema}.field_capture_media (
            media_id uuid primary key,
            session_id uuid references {schema}.field_capture_sessions(session_id),
            event_id uuid references {schema}.field_capture_events(event_id),
            owner_id text not null,
            bucket text not null,
            object_key text not null,
            media_kind text not null check (media_kind in ('photo', 'audio', 'video')),
            content_type text not null,
            content_length bigint not null,
            sha256 text,
            processing_status text not null check (
                processing_status in (
                    'awaiting_upload', 'processing_queued', 'processed', 'failed'
                )
            ),
            transcript text,
            record jsonb not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            unique (bucket, object_key)
        )
        """
    )
    cursor.execute(
        f"""
        create table if not exists {schema}.field_capture_media_jobs (
            media_job_id uuid primary key,
            media_id uuid not null references {schema}.field_capture_media(media_id),
            job_type text not null check (job_type = 'process_media'),
            status text not null check (
                status in ('queued', 'running', 'succeeded', 'failed')
            ),
            attempts integer not null default 0,
            last_error text,
            record jsonb not null,
            created_at timestamptz not null default now(),
            started_at timestamptz,
            completed_at timestamptz
        )
        """
    )
    cursor.execute(
        f"""
        create index if not exists field_capture_track_points_geom_idx
        on {schema}.field_capture_track_points using gist (geom)
        """
    )
    cursor.execute(
        f"""
        create index if not exists field_capture_events_geom_idx
        on {schema}.field_capture_events using gist (geom)
        """
    )
    cursor.execute(
        f"""
        create index if not exists field_capture_events_public_lookup_idx
        on {schema}.field_capture_events (observed_at desc)
        where visibility = 'public'
        """
    )
    cursor.execute(
        f"""
        create index if not exists field_capture_media_jobs_queue_idx
        on {schema}.field_capture_media_jobs (status, created_at)
        where status = 'queued'
        """
    )
