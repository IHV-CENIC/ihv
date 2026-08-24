"""Persist authenticated ChirpStack events with idempotent source merging."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from threading import Lock
from typing import Any, Callable, Mapping
from uuid import UUID, uuid5

from map.postgres_json import json_adapter
from map.sensor_ingestion.contracts import SensorUplink
from map.sensor_ingestion.schema import SCHEMA, initialize_sensor_schema
from map.sensor_ingestion.settings import PostgresSettings
from scripts.time_helpers import parse_rfc3339_ns


_EVENT_NAMESPACE = UUID("53e223dd-67d2-474d-9de6-77492226b64f")
_HISTORICAL_LIVE_MATCH_TOLERANCE_NS = 5_000_000_000


@dataclass(frozen=True)
class WatchdogHeartbeatStatus:
    """Latest cluster-received heartbeat for one external watchdog."""

    payload: Mapping[str, Any]
    received_at: datetime
    age_seconds: float


@dataclass
class SensorRepository:
    """Own connection recovery and transactional sensor-event writes."""

    _connection: Any
    _reconnect: Callable[[], Any] | None = field(default=None, repr=False)
    _lock: Lock = field(default_factory=Lock, repr=False)

    @classmethod
    def from_settings(cls, settings: PostgresSettings) -> "SensorRepository":
        """Open a reconnect-aware repository from validated settings."""

        return cls(
            cls._open_connection(settings),
            _reconnect=lambda: cls._open_connection(settings),
        )

    @staticmethod
    def _open_connection(settings: PostgresSettings) -> Any:
        import psycopg2
        from psycopg2.extras import register_uuid

        connection = psycopg2.connect(
            host=settings.host,
            port=settings.port,
            dbname=settings.database,
            user=settings.user,
            password=settings.password,
            application_name="ihv-sensor-ingestion",
            connect_timeout=20,
        )
        register_uuid(conn_or_curs=connection)
        return connection

    @property
    def connection(self) -> Any:
        """Return a live process-owned connection, reconnecting after closure."""

        if not bool(getattr(self._connection, "closed", False)):
            return self._connection
        if self._reconnect is None:
            return self._connection
        with self._lock:
            return self._ensure_connection_locked()

    def _ensure_connection_locked(self) -> Any:
        if bool(getattr(self._connection, "closed", False)) and self._reconnect is not None:
            self._connection = self._reconnect()
        return self._connection

    def _run_transaction(self, operation: Callable[[Any], Any]) -> Any:
        """Run one transaction and reconnect once after a transport-level failure."""

        import psycopg2

        with self._lock:
            for attempt in range(2):
                connection = self._ensure_connection_locked()
                try:
                    with connection, connection.cursor() as cursor:
                        return operation(cursor)
                except (psycopg2.InterfaceError, psycopg2.OperationalError):
                    if attempt or self._reconnect is None:
                        raise
                    if not bool(getattr(connection, "closed", False)):
                        connection.close()
        raise AssertionError("transaction retry loop exhausted")

    def initialize(self) -> None:
        """Apply the additive sensor schema."""

        self._run_transaction(initialize_sensor_schema)

    def ping(self) -> None:
        """Raise when the configured database cannot serve a trivial query."""

        self._run_transaction(lambda cursor: cursor.execute("select 1"))

    def close(self) -> None:
        """Close the process-owned connection."""

        if not bool(getattr(self._connection, "closed", False)):
            self._connection.close()

    def write_raw_event(
        self,
        event_type: str,
        payload: Mapping[str, Any],
        *,
        source: str = "chirpstack_http",
    ) -> UUID:
        """Persist a non-uplink event and return its stable event identity."""

        event_id, observed_at, observed_at_ns, device_info = _event_identity(
            event_type,
            payload,
        )

        def persist(cursor: Any) -> None:
            _write_event(
                cursor,
                event_id=event_id,
                event_type=event_type,
                observed_at=observed_at,
                observed_at_ns=observed_at_ns,
                dev_eui=_optional_text(device_info.get("devEui")),
                device_name=_optional_text(device_info.get("deviceName")),
                application_name=_optional_text(device_info.get("applicationName")),
                payload=payload,
                sources=(source,),
            )

        self._run_transaction(persist)
        return event_id

    def write_uplinks(self, uplinks: list[SensorUplink]) -> int:
        """Idempotently persist one bounded batch of canonical uplinks."""

        if not uplinks:
            return 0

        def persist(cursor: Any) -> None:
            resolved_uplinks = _reuse_existing_deduplication_ids(cursor, uplinks)
            _write_events(cursor, resolved_uplinks)
            _write_uplinks(cursor, resolved_uplinks)

        self._run_transaction(persist)
        return len(uplinks)

    def write_uplink(self, uplink: SensorUplink) -> None:
        """Persist one live uplink."""

        self.write_uplinks([uplink])

    def latest_watchdog_heartbeat(self, watchdog_id: str) -> WatchdogHeartbeatStatus | None:
        """Return the newest server-received heartbeat for one watchdog identity."""

        def read(cursor: Any) -> WatchdogHeartbeatStatus | None:
            cursor.execute(
                f"""
                select payload, received_at,
                       extract(epoch from clock_timestamp() - received_at)
                from {SCHEMA}.events
                where event_type = 'watchdog_heartbeat'
                  and payload ->> 'watchdogId' = %s
                order by received_at desc
                limit 1
                """,
                (watchdog_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            return WatchdogHeartbeatStatus(
                payload=dict(row[0]),
                received_at=row[1],
                age_seconds=float(row[2]),
            )

        return self._run_transaction(read)

    def historical_window_stats(
        self,
        start: object,
        stop: object,
        *,
        device_name: str | None = None,
    ) -> tuple[int, int]:
        """Return historical row and decoded-payload counts for a half-open window."""

        def read(cursor: Any) -> tuple[int, int]:
            device_clause = " and device_name = %s" if device_name else ""
            params = (start, stop, device_name) if device_name else (start, stop)
            cursor.execute(
                f"""
                select count(*), count(*) filter (where object != '{{}}'::jsonb)
                from {SCHEMA}.uplinks
                where observed_at >= %s and observed_at < %s
                  and sources @> array['influxdb']::text[]
                  {device_clause}
                """,
                params,
            )
            count, payload_count = cursor.fetchone()
            return int(count), int(payload_count)

        return self._run_transaction(read)

    def historical_range_metadata(
        self,
        start: object,
        stop: object,
        *,
        device_name: str | None = None,
    ) -> tuple[int, object | None, object | None]:
        """Return device cardinality and time bounds for historical rows."""

        def read(cursor: Any) -> tuple[int, object | None, object | None]:
            device_clause = " and device_name = %s" if device_name else ""
            params = (start, stop, device_name) if device_name else (start, stop)
            cursor.execute(
                f"""
                select count(distinct dev_eui), min(observed_at), max(observed_at)
                from {SCHEMA}.uplinks
                where observed_at >= %s and observed_at < %s
                  and sources @> array['influxdb']::text[]
                  {device_clause}
                """,
                params,
            )
            distinct_devices, earliest, latest = cursor.fetchone()
            return int(distinct_devices), earliest, latest

        return self._run_transaction(read)


def _write_event(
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
    cursor.execute(
        f"""
        insert into {SCHEMA}.events (
            event_id, event_type, observed_at, observed_at_ns, dev_eui,
            device_name, application_name, payload, sources
        ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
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


def _write_events(cursor: Any, uplinks: list[SensorUplink]) -> None:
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
            json_adapter(uplink.raw_event or _historical_payload(uplink)),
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
        """,
        rows,
        page_size=1_000,
    )


def _write_uplinks(cursor: Any, uplinks: list[SensorUplink]) -> None:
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


def _reuse_existing_deduplication_ids(
    cursor: Any,
    uplinks: list[SensorUplink],
) -> list[SensorUplink]:
    """Reuse stored UUIDs when replay overlaps an existing natural identity.

    ChirpStack's HTTP event time and the timestamp written by its InfluxDB
    integration describe the same uplink but normally differ by a fraction of a
    second. Exact timestamps remain the strongest identity. When those differ,
    one unambiguous stored row with the same device and frame counter inside a
    five-second boundary is the same physical uplink. All stored sources are
    considered so a rounded ThingsBoard repair also reuses a prior Influx
    historical identity instead of creating a second historical row.
    """

    observed_at_ns = [uplink.observed_at_ns for uplink in uplinks]
    cursor.execute(
        f"""
        select dev_eui, observed_at_ns, f_cnt, deduplication_id
        from {SCHEMA}.uplinks
        where dev_eui = any(%s)
          and observed_at_ns between %s and %s
        """,
        (
            sorted({uplink.dev_eui for uplink in uplinks}),
            min(observed_at_ns) - _HISTORICAL_LIVE_MATCH_TOLERANCE_NS,
            max(observed_at_ns) + _HISTORICAL_LIVE_MATCH_TOLERANCE_NS,
        ),
    )
    rows = cursor.fetchall()
    exact = {
        (dev_eui.strip(), timestamp_ns): deduplication_id
        for dev_eui, timestamp_ns, _f_cnt, deduplication_id in rows
    }
    by_frame_counter: dict[tuple[str, int], list[tuple[int, UUID]]] = {}
    for dev_eui, timestamp_ns, f_cnt, deduplication_id in rows:
        if f_cnt is not None:
            by_frame_counter.setdefault((dev_eui.strip(), f_cnt), []).append(
                (timestamp_ns, deduplication_id)
            )

    def existing_id(uplink: SensorUplink) -> UUID:
        exact_id = exact.get((uplink.dev_eui, uplink.observed_at_ns))
        if exact_id is not None:
            return exact_id
        if uplink.f_cnt is None or "influxdb" not in uplink.sources:
            return uplink.deduplication_id
        candidates = [
            deduplication_id
            for timestamp_ns, deduplication_id in by_frame_counter.get(
                (uplink.dev_eui, uplink.f_cnt), []
            )
            if abs(timestamp_ns - uplink.observed_at_ns) <= _HISTORICAL_LIVE_MATCH_TOLERANCE_NS
        ]
        return candidates[0] if len(candidates) == 1 else uplink.deduplication_id

    return [
        replace(
            uplink,
            deduplication_id=existing_id(uplink),
        )
        for uplink in uplinks
    ]


def _event_identity(
    event_type: str,
    payload: Mapping[str, Any],
) -> tuple[UUID, object | None, int | None, Mapping[str, Any]]:
    deduplication_id = payload.get("deduplicationId")
    observed_at = None
    observed_at_ns = None
    if isinstance(payload.get("time"), str):
        observed_at, observed_at_ns = parse_rfc3339_ns(payload["time"])
    device_info_value = payload.get("deviceInfo", {})
    device_info = device_info_value if isinstance(device_info_value, Mapping) else {}
    if isinstance(deduplication_id, str) and deduplication_id:
        event_id = UUID(deduplication_id)
    else:
        identity = ":".join(
            (
                event_type,
                str(device_info.get("devEui", "")),
                str(observed_at_ns or ""),
                str(payload.get("queueItemId", payload.get("downlinkId", ""))),
            )
        )
        event_id = uuid5(_EVENT_NAMESPACE, identity)
    return event_id, observed_at, observed_at_ns, device_info


def _optional_text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _historical_payload(uplink: SensorUplink) -> dict[str, Any]:
    return {
        "time": uplink.observed_at.isoformat().replace("+00:00", "Z"),
        "deviceInfo": {
            "applicationName": uplink.application_name,
            "deviceName": uplink.device_name,
            "devEui": uplink.dev_eui,
        },
        "fCnt": uplink.f_cnt,
        "fPort": uplink.f_port,
        "object": dict(uplink.object),
        "historical": True,
    }


__all__ = ["SensorRepository", "WatchdogHeartbeatStatus"]
