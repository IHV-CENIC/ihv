"""Own the additive Postgres schema for sensor events and uplinks."""

from __future__ import annotations

from typing import Any


SCHEMA = "chirpstack"


def initialize_sensor_schema(cursor: Any) -> None:
    """Create the query-facing sensor schema, tables, and indexes."""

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
    # The partial expression index is invisible to a planner still holding the pre-migration
    # event distribution. Refresh it in the same schema transaction rather than waiting for
    # the default 10 percent auto-analyze threshold on a multi-million-row event table.
    cursor.execute(f"analyze {SCHEMA}.events")


__all__ = ["SCHEMA", "initialize_sensor_schema"]
