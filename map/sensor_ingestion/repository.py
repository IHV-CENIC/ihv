"""Persist authenticated ChirpStack events with idempotent source merging."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from typing import Any, Callable, Mapping, cast
from uuid import UUID

from map.postgres_runtime import ReconnectablePostgresRepository, open_postgres_connection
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


def _read_historical_uplink_window(
    cursor: Any,
    *,
    projection: str,
    start: object,
    stop: object,
    device_name: str | None,
) -> tuple[Any, ...]:
    """Execute an aggregate over the shared historical uplink scope.

    Args:
        cursor: Active sensor-repository transaction cursor.
        projection: Trusted SQL projection owned by the calling repository method.
        start: Inclusive lower bound for observation timestamps.
        stop: Exclusive upper bound for observation timestamps.
        device_name: Optional exact device-name filter.

    Returns:
        The aggregate query's single result row.
    """

    device_clause = " and device_name = %s" if device_name else ""
    params = (start, stop, device_name) if device_name else (start, stop)
    cursor.execute(
        f"""
        select {projection}
        from {SCHEMA}.uplinks
        where observed_at >= %s and observed_at < %s
          and sources @> array['influxdb']::text[]
          {device_clause}
        """,
        params,
    )
    return cast(tuple[Any, ...], cursor.fetchone())


@dataclass(frozen=True)
class WatchdogHeartbeatStatus:
    """Latest cluster-received heartbeat for one external watchdog."""

    payload: Mapping[str, Any]
    received_at: datetime
    age_seconds: float


@dataclass
class SensorRepository(ReconnectablePostgresRepository):
    """Own sensor transactions and queries over the shared reconnectable lifecycle.

    Attributes:
        _connection: Current process-owned psycopg2-compatible connection.
        _reconnect: Optional factory for replacing a closed connection.
        _lock: Lock shared by connection replacement and complete transaction attempts.
    """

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
        """Open one sensor-ingestion connection with its runtime identity and deadlines.

        Args:
            settings: Validated sensor-ingestion PostgreSQL settings.
            connect_timeout_seconds: Connection-establishment deadline in seconds.
            statement_timeout_ms: Optional server-side statement deadline in milliseconds.
            lock_timeout_ms: Optional server-side lock-wait deadline in milliseconds.

        Returns:
            UUID-enabled psycopg2-compatible connection.
        """

        return open_postgres_connection(
            settings,
            application_name="ihv-sensor-ingestion",
            connect_timeout=connect_timeout_seconds,
            statement_timeout_ms=statement_timeout_ms,
            lock_timeout_ms=lock_timeout_ms,
        )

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
                    if not self._connection_is_closed(connection):
                        connection.close()
        raise AssertionError("transaction retry loop exhausted")

    def initialize(self) -> None:
        """Apply the additive sensor schema."""

        self._run_transaction(initialize_sensor_schema)

    def ping(self) -> None:
        """Raise when the configured database cannot serve a trivial query."""

        self._run_transaction(lambda cursor: cursor.execute("select 1"))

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
        """Return historical row and decoded-payload counts for a half-open window.

        Args:
            start: Inclusive lower bound for observation timestamps.
            stop: Exclusive upper bound for observation timestamps.
            device_name: Optional exact device-name filter.

        Returns:
            Total and decoded-payload row counts for Influx-sourced uplinks.
        """

        count, payload_count = self._run_transaction(
            lambda cursor: _read_historical_uplink_window(
                cursor,
                projection="count(*), count(*) filter (where object != '{}'::jsonb)",
                start=start,
                stop=stop,
                device_name=device_name,
            )
        )
        return int(count), int(payload_count)

    def historical_range_metadata(
        self,
        start: object,
        stop: object,
        *,
        device_name: str | None = None,
    ) -> tuple[int, object | None, object | None]:
        """Return device cardinality and time bounds for historical rows.

        Args:
            start: Inclusive lower bound for observation timestamps.
            stop: Exclusive upper bound for observation timestamps.
            device_name: Optional exact device-name filter.

        Returns:
            Distinct device count, earliest timestamp, and latest timestamp for
            Influx-sourced uplinks.
        """

        distinct_devices, earliest, latest = self._run_transaction(
            lambda cursor: _read_historical_uplink_window(
                cursor,
                projection="count(distinct dev_eui), min(observed_at), max(observed_at)",
                start=start,
                stop=stop,
                device_name=device_name,
            )
        )
        return int(distinct_devices), earliest, latest


__all__ = ["SensorRepository", "WatchdogHeartbeatStatus"]
