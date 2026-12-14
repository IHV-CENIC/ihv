"""Check that each delivery sink of the Mac archive keeps delivering.

The archive replay sends each LoRaWAN uplink to ThingsBoard, InfluxDB, and the sensor API
(``postgres_http``). The ``delivery-backlog`` check counts outstanding rows for all sinks
together. These checks fail for one sink, so the failed check names the sink that stopped.
A sink check fails in two cases:

- A row is still undelivered 15 minutes after its first attempt. This catches a sink that
  refuses rows, including rows that it refused during an outage and has not yet taken.
- Rows have been due for 15 minutes, and the sink had no success in 15 minutes. This catches
  a stopped replay. A due row is a pending row past its retry time, or an in-progress row past
  its lease.

A drain after a stopped replay passes, because the sink keeps delivering while due rows wait.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields

from k8s.monitoring import monitor_checks
from sensors.chirpstack.local_archive import watchdog_compose_checks, watchdog_contracts
from sensors.chirpstack.local_archive.schema import SINKS

WINDOW_SECONDS = 900
"""How long a row can stay undelivered, and how far back the success count reaches."""

ATTEMPT_SCAN_ROWS = 50_000
"""Newest attempt rows that the query reads. The replay makes under 3,000 in 15 minutes."""

ERROR_CHARACTERS = 160
"""Length limit for the newest error. With it, a summary stays under 300 characters."""

_SINK_ARRAY = ", ".join(f"'{sink}'" for sink in SINKS)

DELIVERY_SNAPSHOT_SQL = f"""
with recent as (
  select sink, succeeded, error, attempt_id
  from ihv_archive.delivery_attempts
  where attempt_id > (
    select coalesce(max(attempt_id), 0) from ihv_archive.delivery_attempts
  ) - {ATTEMPT_SCAN_ROWS}
    and started_at >= now() - make_interval(secs => {WINDOW_SECONDS})
),
retried as (
  select d.sink, (
    select min(a.started_at) from ihv_archive.delivery_attempts as a
    where a.deduplication_id = d.deduplication_id and a.sink = d.sink
  ) as first_attempt_at
  from ihv_archive.deliveries as d
  where d.status in ('pending', 'in_progress', 'blocked') and d.attempt_count > 0
)
select json_object_agg(sink.name, json_build_object(
  'failing_rows', (
    select count(*) from retried as r
    where r.sink = sink.name
      and r.first_attempt_at <= now() - make_interval(secs => {WINDOW_SECONDS})
  ),
  'overdue_rows', (
    select count(*) from ihv_archive.deliveries as d
    where d.sink = sink.name and (
      (d.status = 'pending'
        and d.next_attempt_at <= now() - make_interval(secs => {WINDOW_SECONDS}))
      or (d.status = 'in_progress'
        and d.lease_until <= now() - make_interval(secs => {WINDOW_SECONDS}))
    )
  ),
  'successes', (select count(*) from recent as r where r.sink = sink.name and r.succeeded),
  'failures', (
    select count(*) from recent as r where r.sink = sink.name and r.succeeded is false
  ),
  'last_error', (
    select left(r.error, {ERROR_CHARACTERS}) from recent as r
    where r.sink = sink.name and r.succeeded is false
    order by r.attempt_id desc limit 1
  )
)) from unnest(array[{_SINK_ARRAY}]) as sink(name);
""".strip()


@dataclass(frozen=True)
class SinkDelivery:
    """Delivery counts for one sink.

    Attributes:
        failing_rows: Rows still undelivered at least one window after their first attempt.
        overdue_rows: Rows due for at least one window: pending rows past their retry time,
            and in-progress rows past their lease.
        successes: Successful attempts in the last window.
        failures: Failed attempts in the last window.
        last_error: Newest error text in the last window, if any.
    """

    failing_rows: int
    overdue_rows: int
    successes: int
    failures: int
    last_error: str | None


_COUNT_FIELDS = tuple(
    field.name for field in fields(SinkDelivery) if field.name != "last_error"
)


def delivery_snapshot(
    config: watchdog_contracts.WatchdogConfig,
    runner: watchdog_contracts.CommandExecutor,
) -> dict[str, SinkDelivery]:
    """Read the delivery counts of every sink in one query.

    Args:
        config: Compose project configuration.
        runner: Bounded command executor.

    Returns:
        Counts for each sink, in schema order.

    Raises:
        RuntimeError: If the result does not name exactly the schema sinks, or a count is
            missing or has the wrong type.
        json.JSONDecodeError: If PostgreSQL output is not valid JSON.
    """

    value = watchdog_compose_checks.archive_query(config, runner, DELIVERY_SNAPSHOT_SQL)
    if not isinstance(value, dict) or set(value) != set(SINKS):
        raise RuntimeError(f"delivery snapshot must name the sinks {', '.join(SINKS)}")
    snapshot = {}
    for sink in SINKS:
        observed = value[sink] if isinstance(value[sink], dict) else {}
        counts = [observed.get(field) for field in _COUNT_FIELDS]
        error = observed.get("last_error")
        if not all(type(count) is int for count in counts) or not (
            error is None or isinstance(error, str)
        ):
            raise RuntimeError(f"delivery snapshot for {sink} has missing or invalid counts")
        snapshot[sink] = SinkDelivery(
            **{field: observed[field] for field in _COUNT_FIELDS}, last_error=error
        )
    return snapshot


def sink_check(sink: str, delivery: SinkDelivery) -> monitor_checks.CheckResult:
    """Fail when rows stay refused, or when due rows wait while the sink delivers nothing.

    Args:
        sink: Delivery sink name from the archive schema.
        delivery: Counts for that sink.

    Returns:
        The health result for that sink.
    """

    stalled = delivery.overdue_rows > 0 and delivery.successes == 0
    summary = (
        f"{sink} over {WINDOW_SECONDS // 60} min: failing_rows={delivery.failing_rows}, "
        f"overdue_rows={delivery.overdue_rows}, successes={delivery.successes}, "
        f"failures={delivery.failures}"
    )
    if delivery.last_error:
        summary += f". Last error: {delivery.last_error}"
    return monitor_checks.CheckResult(
        name=f"delivery-{sink.replace('_', '-')}",
        ok=delivery.failing_rows == 0 and not stalled,
        summary=summary,
        details={**asdict(delivery), "window_seconds": WINDOW_SECONDS},
    )


def delivery_checks(snapshot: dict[str, SinkDelivery]) -> list[monitor_checks.CheckResult]:
    """Return one delivery check for each sink, in schema order.

    Args:
        snapshot: Counts for each sink from :func:`delivery_snapshot`.

    Returns:
        The sink health results.
    """

    return [sink_check(sink, snapshot[sink]) for sink in SINKS]


__all__ = [
    "DELIVERY_SNAPSHOT_SQL",
    "SinkDelivery",
    "delivery_checks",
    "delivery_snapshot",
    "sink_check",
]
