"""Persist authenticated ChirpStack events with idempotent source merging."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from typing import Any, Callable, Mapping
from uuid import UUID

from map.postgres_runtime import open_postgres_connection
from map.sensor_ingestion.contracts import SensorUplink
from map.sensor_ingestion.event_records import project_event
from map.sensor_ingestion.repository_writes import (
    reuse_existing_deduplication_ids,
    write_event,
    write_events,
    write_uplinks,
)
from map.sensor_ingestion.schema import SCHEMA, initialize_sensor_schema
from map.sensor_ingestion.settings import PostgresSettings


@dataclass(frozen=True)
class WatchdogHeartbeatStatus:
    """Latest cluster-received heartbeat for one external watchdog."""

    payload: Mapping[str, Any]
    received_at: datetime
    age_seconds: float


@dataclass
class SensorRepository:
    """Own connection recovery, transactions, and sensor-event queries."""

    _connection: Any
    _reconnect: Callable[[], Any] | None = field(default=None, repr=False)
    _lock: Lock = field(default_factory=Lock, repr=False)

    @classmethod
    def from_settings(
        cls,
        settings: PostgresSettings,
        *,
        connect_timeout_seconds: int = 20,
        statement_timeout_ms: int | None = None,
        lock_timeout_ms: int | None = None,
    ) -> "SensorRepository":
        """Open a reconnect-aware repository from validated settings."""

        return cls(
            cls._open_connection(
                settings,
                connect_timeout_seconds=connect_timeout_seconds,
                statement_timeout_ms=statement_timeout_ms,
                lock_timeout_ms=lock_timeout_ms,
            ),
            _reconnect=lambda: cls._open_connection(
                settings,
                connect_timeout_seconds=connect_timeout_seconds,
                statement_timeout_ms=statement_timeout_ms,
                lock_timeout_ms=lock_timeout_ms,
            ),
        )

    @staticmethod
    def _open_connection(
        settings: PostgresSettings,
        *,
        connect_timeout_seconds: int,
        statement_timeout_ms: int | None,
        lock_timeout_ms: int | None,
    ) -> Any:
        return open_postgres_connection(
            settings,
            application_name="ihv-sensor-ingestion",
            connect_timeout=connect_timeout_seconds,
            statement_timeout_ms=statement_timeout_ms,
            lock_timeout_ms=lock_timeout_ms,
        )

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

        event = project_event(event_type, payload)

        def persist(cursor: Any) -> None:
            write_event(
                cursor,
                event_id=event.event_id,
                event_type=event_type,
                observed_at=event.observed_at,
                observed_at_ns=event.observed_at_ns,
                dev_eui=event.dev_eui,
                device_name=event.device_name,
                application_name=event.application_name,
                payload=payload,
                sources=(source,),
            )

        self._run_transaction(persist)
        return event.event_id

    def write_uplinks(self, uplinks: list[SensorUplink]) -> int:
        """Idempotently persist one bounded batch of canonical uplinks."""

        if not uplinks:
            return 0

        def persist(cursor: Any) -> None:
            resolved_uplinks = reuse_existing_deduplication_ids(cursor, uplinks)
            write_events(cursor, resolved_uplinks)
            write_uplinks(cursor, resolved_uplinks)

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


__all__ = ["SensorRepository", "WatchdogHeartbeatStatus"]
