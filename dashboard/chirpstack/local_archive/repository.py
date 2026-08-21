"""Persist local MQTT receipts and lease replay work from PostgreSQL."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping
from uuid import UUID

from dashboard.chirpstack.local_archive.contracts import ApplicationEvent, GatewayEvent
from dashboard.chirpstack.local_archive.schema import SCHEMA, SINKS, initialize_archive_schema


@dataclass(frozen=True)
class ReplayItem:
    """One leased native PostgreSQL uplink and its preferred exact MQTT envelope."""

    deduplication_id: UUID
    sink: str
    attempt_id: int
    attempt_count: int
    event_time: datetime
    event_time_ns: int
    tenant_id: UUID
    tenant_name: str
    application_id: UUID
    application_name: str
    device_profile_id: UUID
    device_profile_name: str
    device_name: str
    dev_eui: str
    tags: Mapping[str, str]
    dev_addr: str
    adr: bool
    dr: int
    f_cnt: int
    f_port: int
    confirmed: bool
    data: bytes
    object: Mapping[str, Any]
    rx_info: tuple[Mapping[str, Any], ...]
    tx_info: Mapping[str, Any]
    exact_payload: Mapping[str, Any] | None

    def event_payload(self) -> dict[str, Any]:
        """Return the exact MQTT envelope when available, otherwise reconstruct it."""

        if self.exact_payload is not None:
            return dict(self.exact_payload)
        timestamp = self.event_time.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        return {
            "deduplicationId": str(self.deduplication_id),
            "time": timestamp,
            "deviceInfo": {
                "tenantId": str(self.tenant_id),
                "tenantName": self.tenant_name,
                "applicationId": str(self.application_id),
                "applicationName": self.application_name,
                "deviceProfileId": str(self.device_profile_id),
                "deviceProfileName": self.device_profile_name,
                "deviceName": self.device_name,
                "devEui": self.dev_eui,
                "tags": dict(self.tags),
            },
            "devAddr": self.dev_addr,
            "adr": self.adr,
            "dr": self.dr,
            "fCnt": self.f_cnt,
            "fPort": self.f_port,
            "confirmed": self.confirmed,
            "data": base64.b64encode(self.data).decode("ascii"),
            "object": dict(self.object),
            "rxInfo": [dict(item) for item in self.rx_info],
            "txInfo": dict(self.tx_info),
        }


@dataclass(frozen=True)
class DeviceIntegrations:
    """Read-only ChirpStack device variables and application integrations."""

    variables: Mapping[str, str]
    configurations: Mapping[str, Mapping[str, Any]]


class ArchiveRepository:
    """Open short local transactions so broker acknowledgements follow durable commits."""

    def __init__(self, archive_dsn: str, core_dsn: str | None = None) -> None:
        self.archive_dsn = archive_dsn
        self.core_dsn = core_dsn

    @staticmethod
    def _connect(dsn: str) -> Any:
        import psycopg2
        from psycopg2.extras import register_uuid

        connection = psycopg2.connect(dsn, connect_timeout=10)
        register_uuid(conn_or_curs=connection)
        return connection

    def initialize(self) -> None:
        """Apply the additive archive schema and native-event enqueue trigger."""

        with self._connect(self.archive_dsn) as connection, connection.cursor() as cursor:
            initialize_archive_schema(cursor)

    def record_application_event(
        self,
        event: ApplicationEvent,
        *,
        qos: int,
        retain: bool,
        duplicate: bool,
    ) -> None:
        """Store one exact application JSON envelope and enqueue every sink."""

        from psycopg2.extras import Json

        with self._connect(self.archive_dsn) as connection, connection.cursor() as cursor:
            cursor.execute(
                f"""
                insert into {SCHEMA}.application_events (
                    deduplication_id, event_time, event_time_ns, mqtt_topic, payload,
                    raw_payload, payload_sha256, mqtt_qos, mqtt_retain, mqtt_duplicate
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (deduplication_id) do update set
                    broker_delivery_count =
                        {SCHEMA}.application_events.broker_delivery_count + 1,
                    last_captured_at = now(),
                    mqtt_duplicate =
                        {SCHEMA}.application_events.mqtt_duplicate or excluded.mqtt_duplicate
                """,
                (
                    event.deduplication_id,
                    event.event_time,
                    event.event_time_ns,
                    event.topic,
                    Json(dict(event.payload)),
                    event.raw_payload,
                    event.payload_sha256,
                    qos,
                    retain,
                    duplicate,
                ),
            )
            cursor.execute(
                f"""
                insert into {SCHEMA}.deliveries (deduplication_id, sink)
                select %s, sink from unnest(%s::text[]) as sink
                on conflict (deduplication_id, sink) do nothing
                """,
                (event.deduplication_id, list(SINKS)),
            )

    def record_gateway_event(
        self,
        event: GatewayEvent,
        *,
        message_id: int,
        qos: int,
        retain: bool,
        duplicate: bool,
    ) -> None:
        """Append one opaque gateway receipt, including MQTT retransmitted copies."""

        with self._connect(self.archive_dsn) as connection, connection.cursor() as cursor:
            cursor.execute(
                f"""
                insert into {SCHEMA}.gateway_frames (
                    mqtt_topic, topic_prefix, gateway_id, event_type, raw_payload,
                    payload_sha256, mqtt_message_id, mqtt_qos, mqtt_retain,
                    mqtt_duplicate
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    event.topic,
                    event.topic_prefix,
                    event.gateway_id,
                    event.event_type,
                    event.raw_payload,
                    event.payload_sha256,
                    message_id,
                    qos,
                    retain,
                    duplicate,
                ),
            )

    def claim_deliveries(
        self,
        limit: int,
        lease_seconds: int,
        *,
        sinks: tuple[str, ...] = SINKS,
    ) -> list[ReplayItem]:
        """Lease ready rows and append immutable attempt records in one transaction."""

        if limit < 1:
            raise ValueError("delivery limit must be positive")
        if lease_seconds < 1:
            raise ValueError("lease seconds must be positive")
        if not sinks or not set(sinks).issubset(SINKS):
            raise ValueError("delivery sinks must be a non-empty supported subset")
        with self._connect(self.archive_dsn) as connection, connection.cursor() as cursor:
            cursor.execute(
                f"""
                select
                    delivery.deduplication_id,
                    delivery.sink,
                    delivery.attempt_count,
                    event.time,
                    event.tenant_id,
                    event.tenant_name,
                    event.application_id,
                    event.application_name,
                    event.device_profile_id,
                    event.device_profile_name,
                    event.device_name,
                    event.dev_eui,
                    event.tags,
                    event.dev_addr,
                    event.adr,
                    event.dr,
                    event.f_cnt,
                    event.f_port,
                    event.confirmed,
                    event.data,
                    event.object,
                    event.rx_info,
                    event.tx_info,
                    exact.event_time_ns,
                    exact.payload
                from {SCHEMA}.deliveries as delivery
                join public.event_up as event
                  on event.deduplication_id = delivery.deduplication_id
                left join {SCHEMA}.application_events as exact
                  on exact.deduplication_id = delivery.deduplication_id
                where delivery.next_attempt_at <= now()
                  and delivery.sink = any(%s::text[])
                  and (
                    delivery.status = 'pending'
                    or (
                        delivery.status = 'in_progress'
                        and delivery.lease_until < now()
                    )
                  )
                order by event.time, delivery.sink
                for update of delivery skip locked
                limit %s
                """,
                (list(sinks), limit),
            )
            rows = list(cursor)
            items: list[ReplayItem] = []
            for row in rows:
                attempt_count = int(row[2]) + 1
                cursor.execute(
                    f"""
                    update {SCHEMA}.deliveries
                    set status = 'in_progress',
                        attempt_count = %s,
                        last_attempt_at = now(),
                        lease_until = now() + (%s * interval '1 second'),
                        updated_at = now()
                    where deduplication_id = %s and sink = %s
                    """,
                    (attempt_count, lease_seconds, row[0], row[1]),
                )
                cursor.execute(
                    f"""
                    insert into {SCHEMA}.delivery_attempts (deduplication_id, sink)
                    values (%s, %s)
                    returning attempt_id
                    """,
                    (row[0], row[1]),
                )
                attempt_id = int(cursor.fetchone()[0])
                event_time = row[3]
                exact_time_ns = row[23]
                event_time_ns = (
                    int(exact_time_ns)
                    if exact_time_ns is not None
                    else (
                        int(event_time.timestamp()) * 1_000_000_000
                        + event_time.microsecond * 1_000
                    )
                )
                items.append(
                    ReplayItem(
                        deduplication_id=row[0],
                        sink=str(row[1]),
                        attempt_id=attempt_id,
                        attempt_count=attempt_count,
                        event_time=event_time,
                        event_time_ns=event_time_ns,
                        tenant_id=row[4],
                        tenant_name=str(row[5]),
                        application_id=row[6],
                        application_name=str(row[7]),
                        device_profile_id=row[8],
                        device_profile_name=str(row[9]),
                        device_name=str(row[10]),
                        dev_eui=str(row[11]),
                        tags=dict(row[12]),
                        dev_addr=str(row[13]),
                        adr=bool(row[14]),
                        dr=int(row[15]),
                        f_cnt=int(row[16]),
                        f_port=int(row[17]),
                        confirmed=bool(row[18]),
                        data=bytes(row[19]),
                        object=dict(row[20]),
                        rx_info=tuple(dict(value) for value in row[21]),
                        tx_info=dict(row[22]),
                        exact_payload=dict(row[24]) if row[24] is not None else None,
                    )
                )
            return items

    def mark_delivered(
        self,
        item: ReplayItem,
        *,
        http_status: int | None,
    ) -> None:
        """Commit one successful delivery and close its immutable attempt row."""

        with self._connect(self.archive_dsn) as connection, connection.cursor() as cursor:
            cursor.execute(
                f"""
                update {SCHEMA}.deliveries
                set status = 'delivered', delivered_at = now(), lease_until = null,
                    verified_at = now(), delivery_mode = 'replay',
                    last_http_status = %s, last_error = null, updated_at = now()
                where deduplication_id = %s and sink = %s
                """,
                (http_status, item.deduplication_id, item.sink),
            )
            cursor.execute(
                f"""
                update {SCHEMA}.delivery_attempts
                set finished_at = now(), succeeded = true, http_status = %s
                where attempt_id = %s
                """,
                (http_status, item.attempt_id),
            )

    def mark_verified_through(
        self,
        *,
        cutoff: datetime,
        expected_events: int,
    ) -> int:
        """Close every externally audited delivery at one exact archive boundary."""

        if cutoff.tzinfo is None:
            raise ValueError("verified cutoff must include a timezone")
        if expected_events < 1:
            raise ValueError("expected verified event count must be positive")
        with self._connect(self.archive_dsn) as connection, connection.cursor() as cursor:
            cursor.execute(
                f"""
                select count(*)
                from public.event_up as event
                join {SCHEMA}.application_events as exact
                  on exact.deduplication_id = event.deduplication_id
                where event.time <= %s
                """,
                (cutoff,),
            )
            event_count = int(cursor.fetchone()[0])
            if event_count != expected_events:
                raise ValueError(
                    "verified archive boundary changed: "
                    f"expected {expected_events} events, found {event_count}"
                )
            cursor.execute(
                f"""
                select sink, count(*)
                from {SCHEMA}.deliveries as delivery
                join public.event_up as event using (deduplication_id)
                where event.time <= %s
                group by sink
                order by sink
                """,
                (cutoff,),
            )
            counts = {str(sink): int(count) for sink, count in cursor}
            expected_counts = {sink: expected_events for sink in SINKS}
            if counts != expected_counts:
                raise ValueError(
                    "verified delivery boundary is incomplete: "
                    f"expected {expected_counts}, found {counts}"
                )
            cursor.execute(
                f"""
                update {SCHEMA}.deliveries as delivery
                set status = 'delivered',
                    delivered_at = coalesce(delivery.delivered_at, now()),
                    verified_at = now(),
                    delivery_mode = 'direct_verified',
                    lease_until = null,
                    last_error = null,
                    updated_at = now()
                from public.event_up as event
                where event.deduplication_id = delivery.deduplication_id
                  and event.time <= %s
                """,
                (cutoff,),
            )
            return int(cursor.rowcount)

    def mark_failed(
        self,
        item: ReplayItem,
        error: str,
        *,
        http_status: int | None,
        blocked: bool = False,
    ) -> None:
        """Return one delivery to bounded retry, or block a missing configuration."""

        safe_error = error.replace("\r", " ").replace("\n", " ")[:1_000]
        retry_delay = min(3_600, 2 ** min(item.attempt_count, 12))
        with self._connect(self.archive_dsn) as connection, connection.cursor() as cursor:
            cursor.execute(
                f"""
                update {SCHEMA}.deliveries
                set status = %s,
                    next_attempt_at = case
                        when %s then next_attempt_at
                        else now() + (%s * interval '1 second')
                    end,
                    lease_until = null,
                    last_http_status = %s,
                    last_error = %s,
                    updated_at = now()
                where deduplication_id = %s and sink = %s
                """,
                (
                    "blocked" if blocked else "pending",
                    blocked,
                    retry_delay,
                    http_status,
                    safe_error,
                    item.deduplication_id,
                    item.sink,
                ),
            )
            cursor.execute(
                f"""
                update {SCHEMA}.delivery_attempts
                set finished_at = now(), succeeded = false, http_status = %s, error = %s
                where attempt_id = %s
                """,
                (http_status, safe_error, item.attempt_id),
            )

    def device_integrations(self, dev_eui: str) -> DeviceIntegrations:
        """Read one device's durable local sink-configuration snapshot."""

        integrations = self._local_device_integrations(dev_eui)
        if integrations is not None:
            return integrations
        self.snapshot_integrations(dev_eui=dev_eui)
        integrations = self._local_device_integrations(dev_eui)
        if integrations is None:
            raise ValueError(f"no ChirpStack device or integrations for DevEUI {dev_eui}")
        return integrations

    def snapshot_integrations(self, *, dev_eui: str | None = None) -> int:
        """Merge current ChirpStack sink credentials into the durable local archive."""

        if self.core_dsn is None:
            raise ValueError("core PostgreSQL DSN is required for replay")
        with self._connect(self.core_dsn) as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    encode(device.dev_eui, 'hex'),
                    device.application_id,
                    device.variables,
                    integration.kind,
                    integration.configuration
                from public.device as device
                join public.application_integration as integration
                  on integration.application_id = device.application_id
                where %s::text is null or device.dev_eui = decode(%s, 'hex')
                order by device.dev_eui, integration.kind
                """,
                (dev_eui, dev_eui),
            )
            rows = list(cursor)
        snapshots: dict[str, tuple[Any, dict[str, str], dict[str, Mapping[str, Any]]]] = {}
        for row_dev_eui, application_id, variables, kind, configuration in rows:
            key = str(row_dev_eui).lower()
            if key not in snapshots:
                snapshots[key] = (
                    application_id,
                    {str(name): str(value) for name, value in dict(variables).items()},
                    {},
                )
            snapshots[key][2][str(kind)] = _unwrap_configuration(configuration)
        if not snapshots:
            return 0

        from psycopg2.extras import Json

        with self._connect(self.archive_dsn) as connection, connection.cursor() as cursor:
            for row_dev_eui, (application_id, variables, configurations) in snapshots.items():
                cursor.execute(
                    f"""
                    insert into {SCHEMA}.sink_configurations (
                        dev_eui, application_id, variables, configurations
                    ) values (%s, %s, %s, %s)
                    on conflict (dev_eui) do update set
                        application_id = excluded.application_id,
                        variables = {SCHEMA}.sink_configurations.variables
                            || excluded.variables,
                        configurations = {SCHEMA}.sink_configurations.configurations
                            || excluded.configurations,
                        refreshed_at = now()
                    """,
                    (
                        row_dev_eui,
                        application_id,
                        Json(variables),
                        Json(configurations),
                    ),
                )
        return len(snapshots)

    def _local_device_integrations(self, dev_eui: str) -> DeviceIntegrations | None:
        with self._connect(self.archive_dsn) as connection, connection.cursor() as cursor:
            cursor.execute(
                f"""
                select variables, configurations
                from {SCHEMA}.sink_configurations
                where dev_eui = %s
                """,
                (dev_eui.lower(),),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        return DeviceIntegrations(
            {str(key): str(value) for key, value in dict(row[0]).items()},
            {
                str(kind): _unwrap_configuration(configuration)
                for kind, configuration in dict(row[1]).items()
            },
        )

    def summary(self) -> dict[str, int]:
        """Return credential-free archive and delivery counts for health reporting."""

        with self._connect(self.archive_dsn) as connection, connection.cursor() as cursor:
            cursor.execute(
                f"""
                select
                    (select count(*) from {SCHEMA}.application_events),
                    (
                        select coalesce(sum(broker_delivery_count), 0)
                        from {SCHEMA}.application_events
                    ),
                    (select count(*) from {SCHEMA}.gateway_frames),
                    (select count(*) from {SCHEMA}.deliveries where status = 'pending'),
                    (select count(*) from {SCHEMA}.deliveries where status = 'in_progress'),
                    (select count(*) from {SCHEMA}.deliveries where status = 'delivered'),
                    (select count(*) from {SCHEMA}.deliveries where status = 'blocked'),
                    (
                        select count(*) from {SCHEMA}.deliveries
                        where delivery_mode = 'direct_verified'
                    ),
                    (
                        select count(*) from {SCHEMA}.deliveries
                        where delivery_mode = 'replay'
                    ),
                    (select count(*) from {SCHEMA}.application_events where mqtt_qos = 0),
                    (select count(*) from {SCHEMA}.gateway_frames where mqtt_qos = 0),
                    (select count(*) from {SCHEMA}.sink_configurations)
                """
            )
            row = cursor.fetchone()
        return dict(
            zip(
                (
                    "application_events",
                    "application_receipts",
                    "gateway_frames",
                    "pending",
                    "in_progress",
                    "delivered",
                    "blocked",
                    "direct_verified",
                    "replayed",
                    "application_qos0",
                    "gateway_qos0",
                    "configuration_snapshots",
                ),
                (int(value) for value in row),
            )
        )


def _unwrap_configuration(value: object) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError("ChirpStack integration configuration must be a JSON object")
    if len(value) == 1:
        nested = next(iter(value.values()))
        if isinstance(nested, Mapping):
            return dict(nested)
    return dict(value)


__all__ = [
    "ArchiveRepository",
    "DeviceIntegrations",
    "ReplayItem",
]
