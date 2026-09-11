"""Own the additive schema layered onto ChirpStack's integration database."""

from __future__ import annotations

from typing import Any
import time


SCHEMA = "ihv_archive"
SINKS = ("thingsboard", "influxdb", "postgres_http")


def initialize_archive_database(archive_dsn: str) -> None:
    """Apply the additive archive schema in one bounded transaction.

    Args:
        archive_dsn: Local archive PostgreSQL data-source name.
    """

    from sensors.chirpstack.local_archive import postgres_connection
    from psycopg2.errors import DeadlockDetected

    for attempt in range(3):
        connection = postgres_connection.open_postgres_connection(archive_dsn)
        try:
            with connection, connection.cursor() as cursor:
                initialize_archive_schema(cursor)
            return
        except DeadlockDetected:
            if attempt == 2:
                raise
        finally:
            connection.close()
        time.sleep(0.2 * (attempt + 1))


def initialize_archive_schema(cursor: Any) -> None:
    """Create raw MQTT archives and the durable per-sink delivery ledger."""

    statements = (
        "select pg_advisory_xact_lock(424242019119)",
        f"create schema if not exists {SCHEMA}",
        f"""
        create table if not exists {SCHEMA}.application_events (
            deduplication_id uuid primary key,
            event_time timestamptz not null,
            event_time_ns bigint not null,
            mqtt_topic text not null,
            payload jsonb not null,
            raw_payload bytea not null,
            payload_sha256 char(64) not null,
            mqtt_qos smallint not null,
            mqtt_retain boolean not null,
            mqtt_duplicate boolean not null,
            broker_delivery_count integer not null default 1,
            captured_at timestamptz not null default now(),
            last_captured_at timestamptz not null default now(),
            check (mqtt_qos between 0 and 2),
            check (broker_delivery_count > 0)
        )
        """,
        f"""
        create table if not exists {SCHEMA}.gateway_frames (
            gateway_frame_id bigserial primary key,
            mqtt_topic text not null,
            topic_prefix text not null,
            gateway_id char(16) not null,
            event_type text not null,
            raw_payload bytea not null,
            payload_sha256 char(64) not null,
            mqtt_message_id integer not null,
            mqtt_qos smallint not null,
            mqtt_retain boolean not null,
            mqtt_duplicate boolean not null,
            captured_at timestamptz not null default now(),
            check (mqtt_qos between 0 and 2),
            check (mqtt_message_id between 0 and 65535)
        )
        """,
        f"""
        alter table {SCHEMA}.gateway_frames
        add column if not exists mqtt_message_id integer
        """,
        f"""
        update {SCHEMA}.gateway_frames
        set mqtt_message_id = 0
        where mqtt_message_id is null
        """,
        f"""
        alter table {SCHEMA}.gateway_frames
        alter column mqtt_message_id set not null
        """,
        f"""
        do $$
        begin
            if not exists (
                select 1
                from pg_constraint
                where conname = 'gateway_frames_mqtt_message_id_check'
                  and conrelid = '{SCHEMA}.gateway_frames'::regclass
            ) then
                alter table {SCHEMA}.gateway_frames
                add constraint gateway_frames_mqtt_message_id_check
                check (mqtt_message_id between 0 and 65535);
            end if;
        end;
        $$
        """,
        f"""
        alter table {SCHEMA}.gateway_frames
        drop constraint if exists gateway_frames_mqtt_topic_payload_sha256_key
        """,
        f"""
        create table if not exists {SCHEMA}.deliveries (
            deduplication_id uuid not null,
            sink text not null,
            status text not null default 'pending',
            attempt_count integer not null default 0,
            next_attempt_at timestamptz not null default now(),
            lease_until timestamptz,
            last_attempt_at timestamptz,
            delivered_at timestamptz,
            verified_at timestamptz,
            delivery_mode text,
            last_http_status integer,
            last_error text,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            primary key (deduplication_id, sink),
            check (sink in ('thingsboard', 'influxdb', 'postgres_http')),
            check (status in ('pending', 'in_progress', 'delivered', 'blocked')),
            check (delivery_mode is null or delivery_mode in ('direct_verified', 'replay')),
            check (attempt_count >= 0)
        )
        """,
        f"""
        alter table {SCHEMA}.deliveries
        add column if not exists verified_at timestamptz
        """,
        f"""
        alter table {SCHEMA}.deliveries
        add column if not exists delivery_mode text
        """,
        f"""
        do $$
        begin
            if not exists (
                select 1
                from pg_constraint
                where conname = 'deliveries_delivery_mode_check'
                  and conrelid = '{SCHEMA}.deliveries'::regclass
            ) then
                alter table {SCHEMA}.deliveries
                add constraint deliveries_delivery_mode_check
                check (
                    delivery_mode is null
                    or delivery_mode in ('direct_verified', 'replay')
                );
            end if;
        end;
        $$
        """,
        f"""
        create table if not exists {SCHEMA}.integration_cutover_backups (
            cutover_id uuid not null,
            application_id uuid not null,
            kind text not null,
            created_at timestamptz not null,
            updated_at timestamptz not null,
            configuration jsonb not null,
            captured_at timestamptz not null default now(),
            primary key (cutover_id, application_id, kind)
        )
        """,
        f"""
        create table if not exists {SCHEMA}.sink_configurations (
            dev_eui char(16) primary key,
            application_id uuid not null,
            variables jsonb not null,
            configurations jsonb not null,
            refreshed_at timestamptz not null default now()
        )
        """,
        f"""
        create table if not exists {SCHEMA}.delivery_attempts (
            attempt_id bigserial primary key,
            deduplication_id uuid not null,
            sink text not null,
            started_at timestamptz not null default now(),
            finished_at timestamptz,
            succeeded boolean,
            http_status integer,
            error text,
            check (sink in ('thingsboard', 'influxdb', 'postgres_http'))
        )
        """,
        f"""
        create index if not exists ihv_archive_application_events_time_idx
        on {SCHEMA}.application_events (event_time desc)
        """,
        f"""
        create index if not exists ihv_archive_gateway_frames_time_idx
        on {SCHEMA}.gateway_frames (captured_at desc)
        """,
        f"""
        create index if not exists ihv_archive_gateway_frames_gateway_time_idx
        on {SCHEMA}.gateway_frames (gateway_id, captured_at desc)
        """,
        f"""
        create index if not exists ihv_archive_gateway_frames_redelivery_idx
        on {SCHEMA}.gateway_frames (
            mqtt_topic, payload_sha256, mqtt_message_id, captured_at desc
        )
        """,
        f"""
        create index if not exists ihv_archive_deliveries_ready_idx
        on {SCHEMA}.deliveries (status, next_attempt_at, sink)
        """,
        f"""
        create index if not exists ihv_archive_delivery_attempts_event_idx
        on {SCHEMA}.delivery_attempts (deduplication_id, sink, started_at desc)
        """,
        f"""
        create or replace function {SCHEMA}.enqueue_uplink_deliveries()
        returns trigger
        language plpgsql
        as $$
        begin
            insert into {SCHEMA}.deliveries (deduplication_id, sink)
            select new.deduplication_id, sink
            from unnest(array['thingsboard', 'influxdb', 'postgres_http']) as sink
            on conflict (deduplication_id, sink) do nothing;
            return new;
        end;
        $$
        """,
        f"""
        do $$
        begin
            if to_regclass('public.event_up') is not null
               and not exists (
                   select 1 from pg_trigger where tgname = 'ihv_archive_enqueue_uplink'
               ) then
                create trigger ihv_archive_enqueue_uplink
                after insert on public.event_up
                for each row execute function {SCHEMA}.enqueue_uplink_deliveries();
            end if;
        end;
        $$
        """,
        f"""
        do $$
        begin
            if to_regclass('public.event_up') is not null then
                insert into {SCHEMA}.deliveries (deduplication_id, sink)
                select event_up.deduplication_id, sink
                from public.event_up
                cross join unnest(
                    array['thingsboard', 'influxdb', 'postgres_http']
                ) as sink
                on conflict (deduplication_id, sink) do nothing;
            end if;
        end;
        $$
        """,
    )
    for statement in statements:
        cursor.execute(statement)


__all__ = [
    "SCHEMA",
    "SINKS",
    "initialize_archive_database",
    "initialize_archive_schema",
]
