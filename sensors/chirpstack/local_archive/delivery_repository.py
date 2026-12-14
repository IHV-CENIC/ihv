"""Lease and settle local-archive replay deliveries in PostgreSQL."""

from __future__ import annotations

from datetime import datetime

from sensors.chirpstack.local_archive import postgres_connection
from sensors.chirpstack.local_archive.delivery_contracts import (
    ReplayItem as _ReplayItem,
)
from sensors.chirpstack.local_archive.delivery_contracts import (
    replay_item_from_row as _replay_item_from_row,
)
from sensors.chirpstack.local_archive.schema import SCHEMA, SINKS


MAX_RETRY_DELAY_SECONDS = 300


class ArchiveDeliveryRepository:
    """Own replay leases, delivery outcomes, verified boundaries, and status reads."""

    def __init__(self, archive_dsn: str) -> None:
        """Bind the repository to one archive database.

        Args:
            archive_dsn: Connection string for the local archive database.
        """

        self.archive_dsn = archive_dsn
        self._next_sink: str | None = None

    def claim_deliveries(
        self,
        limit: int,
        lease_seconds: int,
        *,
        sinks: tuple[str, ...] = SINKS,
    ) -> list[_ReplayItem]:
        """Lease ready rows with rotating sink preference and transactional attempt records.

        Within a sink, rows without an attempt go first, then retried rows, each in event
        order. On December 12 the 145 oldest ThingsBoard rows failed at each attempt and took
        every claim for about 40 hours, so no later row reached ThingsBoard.
        """

        if limit < 1:
            raise ValueError("delivery limit must be positive")
        if lease_seconds < 1:
            raise ValueError("lease seconds must be positive")
        if not sinks or not set(sinks).issubset(SINKS):
            raise ValueError("delivery sinks must be a non-empty supported subset")
        preferred_sinks = sinks
        if self._next_sink is not None and self._next_sink in sinks:
            offset = sinks.index(self._next_sink)
            preferred_sinks = sinks[offset:] + sinks[:offset]
        with (
            postgres_connection.open_postgres_connection(self.archive_dsn) as connection,
            connection.cursor() as cursor,
        ):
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
                order by
                    array_position(%s::text[], delivery.sink),
                    delivery.attempt_count > 0,
                    event.time
                for update of delivery skip locked
                limit %s
                """,
                (list(sinks), list(preferred_sinks), limit),
            )
            rows = list(cursor)
            items: list[_ReplayItem] = []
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
                items.append(
                    _replay_item_from_row(
                        row,
                        attempt_id=attempt_id,
                        attempt_count=attempt_count,
                    )
                )
        if items:
            # The cursor is a preference hint, never a substitute for a committed lease.
            self._next_sink = sinks[(sinks.index(items[-1].sink) + 1) % len(sinks)]
        return items

    def mark_delivered(
        self,
        item: _ReplayItem,
        *,
        http_status: int | None,
    ) -> None:
        """Commit one successful delivery and close its immutable attempt row."""

        with (
            postgres_connection.open_postgres_connection(self.archive_dsn) as connection,
            connection.cursor() as cursor,
        ):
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
        with (
            postgres_connection.open_postgres_connection(self.archive_dsn) as connection,
            connection.cursor() as cursor,
        ):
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
        item: _ReplayItem,
        error: str,
        *,
        http_status: int | None,
        blocked: bool = False,
    ) -> None:
        """Return one delivery to bounded retry, or block a missing configuration."""

        safe_error = error.replace("\r", " ").replace("\n", " ")[:1_000]
        retry_delay = min(MAX_RETRY_DELAY_SECONDS, 2 ** min(item.attempt_count, 9))
        with (
            postgres_connection.open_postgres_connection(self.archive_dsn) as connection,
            connection.cursor() as cursor,
        ):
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

    def summary(self) -> dict[str, int]:
        """Return credential-free archive and delivery counts for health reporting."""

        with (
            postgres_connection.open_postgres_connection(self.archive_dsn) as connection,
            connection.cursor() as cursor,
        ):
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


__all__ = ["ArchiveDeliveryRepository"]
