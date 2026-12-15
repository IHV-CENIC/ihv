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
        alter table {schema}.field_capture_events
        add column if not exists deleted_at timestamptz
        """
    )
    cursor.execute(
        f"""
        alter table {schema}.field_capture_events
        add column if not exists revision integer not null default 1
        """
    )
    cursor.execute(
        f"""
        create table if not exists {schema}.field_capture_event_versions (
            event_id uuid not null references {schema}.field_capture_events(event_id),
            revision integer not null,
            operation text not null check (
                operation in ('baseline', 'created', 'updated', 'deleted', 'restored')
            ),
            changed_at timestamptz not null default now(),
            snapshot jsonb not null,
            primary key (event_id, revision)
        )
        """
    )
    cursor.execute(
        f"""
        create or replace function {schema}.field_capture_event_snapshot(
            capture_event {schema}.field_capture_events
        )
        returns jsonb language sql stable as $$
            select jsonb_build_object(
                'session_id', capture_event.session_id,
                'event_type', capture_event.event_type,
                'severity', capture_event.severity,
                'visibility', capture_event.visibility,
                'observed_at', capture_event.observed_at,
                'text', capture_event.text,
                'record', capture_event.record,
                'longitude', st_x(capture_event.geom),
                'latitude', st_y(capture_event.geom),
                'deleted_at', capture_event.deleted_at
            )
        $$
        """
    )
    cursor.execute(
        f"""
        insert into {schema}.field_capture_event_versions
            (event_id, revision, operation, changed_at, snapshot)
        select event.event_id, event.revision, 'baseline', now(),
               {schema}.field_capture_event_snapshot(event)
        from {schema}.field_capture_events as event
        on conflict (event_id, revision) do nothing
        """
    )
    cursor.execute(
        f"""
        create or replace function {schema}.field_capture_event_next_revision()
        returns trigger language plpgsql as $$
        begin
            if TG_OP = 'INSERT' then
                NEW.revision := 1;
            else
                NEW.revision := OLD.revision + 1;
            end if;
            return NEW;
        end;
        $$
        """
    )
    cursor.execute(
        f"""
        create or replace function {schema}.field_capture_event_save_version()
        returns trigger language plpgsql as $$
        declare change_kind text;
        begin
            if TG_OP = 'INSERT' then
                change_kind := 'created';
            elsif OLD.deleted_at is null and NEW.deleted_at is not null then
                change_kind := 'deleted';
            elsif OLD.deleted_at is not null and NEW.deleted_at is null then
                change_kind := 'restored';
            else
                change_kind := 'updated';
            end if;
            insert into {schema}.field_capture_event_versions
                (event_id, revision, operation, snapshot)
            values (
                NEW.event_id, NEW.revision, change_kind,
                {schema}.field_capture_event_snapshot(NEW)
            );
            return NEW;
        end;
        $$
        """
    )
    cursor.execute(
        f"""
        drop trigger if exists field_capture_event_next_revision
            on {schema}.field_capture_events;
        create trigger field_capture_event_next_revision
        before insert or update on {schema}.field_capture_events
        for each row execute function {schema}.field_capture_event_next_revision();
        drop trigger if exists field_capture_event_save_version
            on {schema}.field_capture_events;
        create trigger field_capture_event_save_version
        after insert or update on {schema}.field_capture_events
        for each row execute function {schema}.field_capture_event_save_version();
        """
    )
    cursor.execute(
        f"""
        create or replace function {schema}.field_capture_event_versions_immutable()
        returns trigger language plpgsql as $$
        begin
            raise exception 'Scout event versions cannot be changed or deleted';
        end;
        $$;
        drop trigger if exists field_capture_event_versions_immutable
            on {schema}.field_capture_event_versions;
        create trigger field_capture_event_versions_immutable
        before update or delete on {schema}.field_capture_event_versions
        for each row execute function {schema}.field_capture_event_versions_immutable();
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
