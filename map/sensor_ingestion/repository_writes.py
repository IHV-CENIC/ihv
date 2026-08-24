"""Persist canonical sensor events and uplinks through one SQL write owner."""

from __future__ import annotations

from typing import Any, Mapping
from uuid import UUID

from map.postgres_json import json_adapter
from map.sensor_ingestion.contracts import SensorUplink
from map.sensor_ingestion.event_records import (
    historical_event_payload,
    reconcile_uplink_identities,
    uplink_identity_window,
)
from map.sensor_ingestion.schema import SCHEMA


_EVENT_CONFLICT_CLAUSE = f"""
on conflict (event_id) do update set
    payload = case
        when 'chirpstack_http' = any(excluded.sources) then excluded.payload
        when 'chirpstack_http' = any({SCHEMA}.events.sources)
            then {SCHEMA}.events.payload
        else excluded.payload
    end,
    sources = (
        select array_agg(distinct source order by source)
        from unnest({SCHEMA}.events.sources || excluded.sources) as source
    ),
    updated_at = now()
"""


def write_event(
    cursor: Any,
    *,
    event_id: UUID,
    event_type: str,
    observed_at: object,
    observed_at_ns: int | None,
    dev_eui: str | None,
    device_name: str | None,
    application_name: str | None,
    payload: Mapping[str, Any],
    sources: tuple[str, ...],
) -> None:
    """Insert or source-merge one projected sensor event.

    Live ChirpStack payloads remain authoritative when historical and live
    sources converge on the same stable event identity.
    """

    cursor.execute(
        f"""
        insert into {SCHEMA}.events (
            event_id, event_type, observed_at, observed_at_ns, dev_eui,
            device_name, application_name, payload, sources
        ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        {_EVENT_CONFLICT_CLAUSE}
        """,
        (
            event_id,
            event_type,
            observed_at,
            observed_at_ns,
            dev_eui,
            device_name,
            application_name,
            json_adapter(dict(payload)),
            list(sources),
        ),
    )


def write_events(cursor: Any, uplinks: list[SensorUplink]) -> None:
    """Bulk insert or source-merge event records for canonical uplinks."""

    from psycopg2.extras import execute_values

    rows = [
        (
            uplink.deduplication_id,
            "up",
            uplink.observed_at,
            uplink.observed_at_ns,
            uplink.dev_eui,
            uplink.device_name,
            uplink.application_name,
            json_adapter(uplink.raw_event or historical_event_payload(uplink)),
            list(uplink.sources),
        )
        for uplink in uplinks
    ]
    execute_values(
        cursor,
        f"""
        insert into {SCHEMA}.events (
            event_id, event_type, observed_at, observed_at_ns, dev_eui,
            device_name, application_name, payload, sources
        ) values %s
        {_EVENT_CONFLICT_CLAUSE}
        """,
        rows,
        page_size=1_000,
    )


def write_uplinks(cursor: Any, uplinks: list[SensorUplink]) -> None:
    """Bulk insert or source-merge the canonical uplink records."""

    from psycopg2.extras import execute_values

    rows = [
        (
            uplink.deduplication_id,
            uplink.observed_at,
            uplink.observed_at_ns,
            uplink.tenant_id,
            uplink.tenant_name,
            uplink.application_id,
            uplink.application_name,
            uplink.device_profile_id,
            uplink.device_profile_name,
            uplink.device_name,
            uplink.dev_eui,
            json_adapter(dict(uplink.tags)),
            uplink.dev_addr,
            uplink.adr,
            uplink.dr,
            uplink.f_cnt,
            uplink.f_port,
            uplink.confirmed,
            uplink.data,
            json_adapter(dict(uplink.object)),
            json_adapter(list(uplink.rx_info)),
            json_adapter(dict(uplink.tx_info)),
            list(uplink.sources),
        )
        for uplink in uplinks
    ]
    execute_values(
        cursor,
        f"""
        insert into {SCHEMA}.uplinks (
            deduplication_id, observed_at, observed_at_ns,
            tenant_id, tenant_name, application_id, application_name,
            device_profile_id, device_profile_name, device_name, dev_eui,
            tags, dev_addr, adr, dr, f_cnt, f_port, confirmed, data,
            object, rx_info, tx_info, sources
        ) values %s
        on conflict (deduplication_id) do update set
            tenant_id = coalesce(excluded.tenant_id, {SCHEMA}.uplinks.tenant_id),
            tenant_name = coalesce(excluded.tenant_name, {SCHEMA}.uplinks.tenant_name),
            application_id = coalesce(
                excluded.application_id, {SCHEMA}.uplinks.application_id
            ),
            application_name = excluded.application_name,
            device_profile_id = coalesce(
                excluded.device_profile_id, {SCHEMA}.uplinks.device_profile_id
            ),
            device_profile_name = coalesce(
                excluded.device_profile_name, {SCHEMA}.uplinks.device_profile_name
            ),
            device_name = excluded.device_name,
            tags = {SCHEMA}.uplinks.tags || excluded.tags,
            dev_addr = coalesce(excluded.dev_addr, {SCHEMA}.uplinks.dev_addr),
            adr = coalesce(excluded.adr, {SCHEMA}.uplinks.adr),
            dr = coalesce(excluded.dr, {SCHEMA}.uplinks.dr),
            f_cnt = coalesce(excluded.f_cnt, {SCHEMA}.uplinks.f_cnt),
            f_port = coalesce(excluded.f_port, {SCHEMA}.uplinks.f_port),
            confirmed = coalesce(excluded.confirmed, {SCHEMA}.uplinks.confirmed),
            data = coalesce(excluded.data, {SCHEMA}.uplinks.data),
            object = {SCHEMA}.uplinks.object || excluded.object,
            rx_info = case
                when 'chirpstack_http' = any(excluded.sources) then excluded.rx_info
                when {SCHEMA}.uplinks.rx_info = '[]'::jsonb then excluded.rx_info
                else {SCHEMA}.uplinks.rx_info
            end,
            tx_info = case
                when 'chirpstack_http' = any(excluded.sources) then excluded.tx_info
                else {SCHEMA}.uplinks.tx_info || excluded.tx_info
            end,
            sources = (
                select array_agg(distinct source order by source)
                from unnest({SCHEMA}.uplinks.sources || excluded.sources) as source
            ),
            updated_at = now()
        """,
        rows,
        page_size=1_000,
    )


def reuse_existing_deduplication_ids(
    cursor: Any,
    uplinks: list[SensorUplink],
) -> list[SensorUplink]:
    """Reuse one unambiguous stored identity when replay overlaps a live uplink.

    ChirpStack's HTTP event time and the timestamp written by its InfluxDB
    integration describe the same uplink but normally differ by a fraction of a
    second. Exact timestamps remain the strongest identity. When those differ,
    one unambiguous stored row with the same device and frame counter inside a
    five-second boundary is the same physical uplink. All stored sources are
    considered so a rounded ThingsBoard repair also reuses a prior Influx
    historical identity instead of creating a second historical row.
    """

    dev_euis, first_observed_at_ns, last_observed_at_ns = uplink_identity_window(uplinks)
    cursor.execute(
        f"""
        select dev_eui, observed_at_ns, f_cnt, deduplication_id
        from {SCHEMA}.uplinks
        where dev_eui = any(%s)
          and observed_at_ns between %s and %s
        """,
        (
            dev_euis,
            first_observed_at_ns,
            last_observed_at_ns,
        ),
    )
    return reconcile_uplink_identities(uplinks, cursor.fetchall())


__all__ = [
    "reuse_existing_deduplication_ids",
    "write_event",
    "write_events",
    "write_uplinks",
]
