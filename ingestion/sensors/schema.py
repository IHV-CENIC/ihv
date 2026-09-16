"""Own the additive Postgres schema for sensor events and uplinks."""

from __future__ import annotations

from typing import Any


SCHEMA = "chirpstack"


def initialize_sensor_schema(cursor: Any) -> None:
    """Create sensor tables and indexes inside a bounded caller-owned transaction.

    Statistics refresh must run after this transaction commits, so DDL locks are released.
    """

    cursor.execute("set local lock_timeout = '1s'")
    cursor.execute("set local statement_timeout = '30s'")
    cursor.execute(f"create schema if not exists {SCHEMA}")
    cursor.execute(
        f"""
        create table if not exists {SCHEMA}.events (
            event_id uuid primary key,
            event_type text not null,
            observed_at timestamptz,
            observed_at_ns bigint,
            dev_eui char(16),
            device_name text,
            application_name text,
            payload jsonb not null,
            sources text[] not null,
            received_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            unique (event_type, dev_eui, observed_at_ns)
        )
        """
    )
    cursor.execute(
        f"""
        create table if not exists {SCHEMA}.uplinks (
            deduplication_id uuid primary key
                references {SCHEMA}.events(event_id) on delete cascade,
            observed_at timestamptz not null,
            observed_at_ns bigint not null,
            tenant_id uuid,
            tenant_name text,
            application_id uuid,
            application_name text not null,
            device_profile_id uuid,
            device_profile_name text,
            device_name text not null,
            dev_eui char(16) not null,
            tags jsonb not null,
            dev_addr char(8),
            adr boolean,
            dr smallint,
            f_cnt bigint,
            f_port smallint,
            confirmed boolean,
            data bytea,
            object jsonb not null,
            rx_info jsonb not null,
            tx_info jsonb not null,
            sources text[] not null,
            received_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            unique (dev_eui, observed_at_ns)
        )
        """
    )
    cursor.execute(
        f"""
        create index if not exists chirpstack_uplinks_device_time_idx
        on {SCHEMA}.uplinks (dev_eui, observed_at desc)
        """
    )
    cursor.execute(
        f"""
        create index if not exists chirpstack_uplinks_application_time_idx
        on {SCHEMA}.uplinks (application_name, observed_at desc)
        """
    )
    cursor.execute(
        f"""
        create index if not exists chirpstack_uplinks_time_idx
        on {SCHEMA}.uplinks (observed_at desc)
        """
    )
    cursor.execute(
        f"""
        create index if not exists chirpstack_uplinks_sources_idx
        on {SCHEMA}.uplinks using gin (sources)
        """
    )
    cursor.execute(
        f"""
        create index if not exists chirpstack_uplinks_object_idx
        on {SCHEMA}.uplinks using gin (object jsonb_path_ops)
        """
    )
    cursor.execute(
        f"""
        create index if not exists chirpstack_events_type_time_idx
        on {SCHEMA}.events (event_type, observed_at desc)
        """
    )
    cursor.execute(
        f"""
        create index if not exists chirpstack_watchdog_heartbeat_received_idx
        on {SCHEMA}.events ((payload ->> 'watchdogId'), received_at desc)
        where event_type = 'watchdog_heartbeat'
        """
    )
    cursor.execute(
        f"""
        alter table {SCHEMA}.events set (
            autovacuum_analyze_scale_factor = 0.01,
            autovacuum_analyze_threshold = 1000
        )
        """
    )


def check_sensor_schema(cursor: Any) -> None:
    """Check runtime column compatibility without creating or altering database objects.

    Args:
        cursor: Active transaction cursor with database time limits.

    Raises:
        psycopg2.Error: A required table or column is missing or cannot be read.
    """

    cursor.execute(
        f"select event_id, event_type, observed_at, observed_at_ns, dev_eui, device_name, "
        f"application_name, payload, sources, received_at, updated_at from {SCHEMA}.events "
        "limit 0"
    )
    cursor.execute(
        f"select deduplication_id, observed_at, observed_at_ns, tenant_id, tenant_name, "
        "application_id, application_name, device_profile_id, device_profile_name, "
        "device_name, dev_eui, tags, dev_addr, adr, dr, f_cnt, f_port, confirmed, data, "
        f"object, rx_info, tx_info, sources, received_at, updated_at from {SCHEMA}.uplinks "
        "limit 0"
    )


__all__ = ["SCHEMA", "check_sensor_schema", "initialize_sensor_schema"]
