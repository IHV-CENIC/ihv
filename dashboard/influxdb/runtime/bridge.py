#!/usr/bin/env python3
"""Synchronize InfluxDB targets with their PostgreSQL mirrors.

Forward sync mirrors new points in bounded windows. Reverse sync repairs missing
hours with capped attempts and resumable writes. ``bridge_store`` owns database
queries and state. This module owns Influx queries, field mapping, batch commits,
and the order of acknowledged writes and checkpoints.

Rows retain device_name (or dev_eui) and <_measurement>.<_field> identities, scoped
by organization and bucket. Legacy telemetry and recovery tables stay unchanged.
"""

import os
import sys
import time
import logging
import json
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from psycopg2.extras import Json
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

if TYPE_CHECKING or __package__:
    from . import bridge_store
else:
    import bridge_store

# ---------------------------------------------------------------- config

INFLUX_URL = os.getenv("INFLUXDB_URL", "http://nrp-thingsboard-influxdb-influxdb2:80")
INFLUX_TOKEN = os.getenv("INFLUXDB_TOKEN")
INFLUX_ORG = os.getenv("INFLUXDB_ORG", "Iron Horse Vineyards")
# Empty (the default) means: discover every org and every bucket on the server,
# so a new org or bucket added by any user is mirrored without a config change.
BUCKETS = [b.strip() for b in os.getenv("INFLUXDB_BUCKETS", "").split(",") if b.strip()]
# influx-internal buckets carry task/monitor noise, not user telemetry
SKIP_BUCKETS = {"_monitoring", "_tasks"}


SYNC_INTERVAL = int(os.getenv("SYNC_INTERVAL", "60"))
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "5000"))
# how far back each reconcile pass compares the two stores, in hours
RECONCILE_WINDOW_H = int(os.getenv("RECONCILE_WINDOW_HOURS", "168"))
# overlap re-read on the forward path, guards against late-arriving points
FORWARD_OVERLAP_S = int(os.getenv("FORWARD_OVERLAP_SECONDS", "120"))
REVERSE_ENABLED = os.getenv("REVERSE_ENABLED", "true").lower() == "true"
# forward catch-up is chunked so a multi-day backlog cannot blow up memory
FORWARD_WINDOW_MIN = int(os.getenv("FORWARD_WINDOW_MINUTES", "15"))
MAX_WINDOWS_PER_CYCLE = int(os.getenv("MAX_WINDOWS_PER_CYCLE", "12"))
# reverse-repair safety rails: a counting bug must not be able to rewrite the
# whole bucket back into Influx
REVERSE_MIN_GAP = int(os.getenv("REVERSE_MIN_GAP", "50"))
# an hour counts as lost only if Influx holds less than this fraction of what
# Timescale holds for it
REVERSE_LOSS_RATIO = float(os.getenv("REVERSE_LOSS_RATIO", "0.5"))
REVERSE_MAX_ATTEMPTS = int(os.getenv("REVERSE_MAX_ATTEMPTS", "3"))
REVERSE_MAX_HOURS = int(os.getenv("REVERSE_MAX_HOURS", "6"))
REVERSE_MAX_POINTS = int(os.getenv("REVERSE_MAX_POINTS", "200000"))


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-5s %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("bridge")


def create_influx_client():
    """Create the client owned and closed by one bridge cycle."""
    return InfluxDBClient(url=INFLUX_URL, token=INFLUX_TOKEN, org=INFLUX_ORG, timeout=120_000)


def discover_targets(client) -> list[bridge_store.BucketTarget]:
    """Every (org, bucket) on the server, so no user's data is missed.

    A bucket created later by any user is picked up on the next cycle with no
    config change - the previous bridge was pinned to a single hard-coded
    bucket, so anything else was silently unprotected.
    """
    targets = []
    orgs = client.organizations_api().find_organizations()
    buckets_api = client.buckets_api()
    for org in orgs:
        offset, page = 0, 100
        while True:
            found = (
                buckets_api.find_buckets(org=org.name, limit=page, offset=offset).buckets or []
            )
            for b in found:
                if b.name in SKIP_BUCKETS or b.name.startswith("_"):
                    continue
                if BUCKETS and b.name not in BUCKETS:
                    continue
                targets.append(bridge_store.BucketTarget(org.name, b.name))
            if len(found) < page:
                break
            offset += page
    return targets


def bootstrap_watermark(client, target: bridge_store.BucketTarget):
    """Start at this target's earliest retained point, or now for an empty bucket."""
    now = datetime.now(timezone.utc)
    query = f"""
    from(bucket: {json.dumps(target.bucket)})
      |> range(start: 0, stop: {format_flux_timestamp(now)})
      |> first(column: "_time")
      |> keep(columns: ["_time"])
      |> group()
      |> min(column: "_time")
    """
    stamps = [
        record.get_time()
        for table in client.query_api().query(query, org=target.organization)
        for record in table.records
        if record.get_time() is not None
    ]
    start = min(stamps) if stamps else now
    bridge_store.set_watermark(target, start)
    return start


# ---------------------------------------------------------------- mapping

SKIP_TAGS = {"result", "table", "_start", "_stop", "_time", "_measurement", "_field", "_value"}


def record_to_row(rec, target: bridge_store.BucketTarget):
    """Influx record -> Timescale row tuple, preserving device identity."""
    tags = {
        k: v for k, v in rec.values.items() if k not in SKIP_TAGS and not k.startswith("_")
    }
    device = tags.get("device_name") or tags.get("dev_eui") or "unknown"
    measurement = f"{rec.get_measurement()}.{rec.get_field()}"

    raw = rec.get_value()
    num, txt = None, None
    if isinstance(raw, bool):
        num = 1.0 if raw else 0.0
    elif isinstance(raw, (int, float)):
        num = float(raw)
    else:
        txt = str(raw)
        try:
            num = float(txt)
            txt = None
        except (TypeError, ValueError):
            pass

    return (
        rec.get_time(),
        device,
        measurement,
        num,
        txt,
        Json(tags),
        target.bucket,
        target.organization,
    )


# ---------------------------------------------------------------- forward


def format_flux_timestamp(t: datetime) -> str:
    """Format UTC range boundaries to seconds, retaining the recovered precision."""
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sync_forward(client, target: bridge_store.BucketTarget):
    """Influx -> Timescale, incremental from the stored watermark.

    Walks forward in bounded time windows and commits the watermark after each
    one. Catching up after an outage can span days of a multi-million-point
    bucket, and pulling that as a single Flux range exhausts memory and makes
    no progress if it is interrupted.
    """
    org, bucket = target
    key = target.label
    watermark = bridge_store.get_watermark(target)
    if watermark is None:
        watermark = bootstrap_watermark(client, target)
    start = watermark - timedelta(seconds=FORWARD_OVERLAP_S)
    now = datetime.now(timezone.utc)
    grand_total, windows = 0, 0

    while start < now and windows < MAX_WINDOWS_PER_CYCLE:
        stop = min(start + timedelta(minutes=FORWARD_WINDOW_MIN), now)
        q = f"""
        from(bucket: {json.dumps(bucket)})
          |> range(start: {format_flux_timestamp(start)}, stop: {format_flux_timestamp(stop)})
          |> filter(fn: (r) => r["_measurement"] != "")
        """
        total, newest = 0, start
        rows = []
        with bridge_store.timescale_connection() as c, c.cursor() as cur:
            for table in client.query_api().query(q, org=org):
                for rec in table.records:
                    row = record_to_row(rec, target)
                    rows.append(row)
                    if row[0] and row[0] > newest:
                        newest = row[0]
                    total += 1
                    if len(rows) >= BATCH_SIZE:
                        rows = bridge_store.flush(cur, rows)
                        c.commit()
            bridge_store.flush(cur, rows)
            c.commit()

        # advance past the window even when it was empty, otherwise a quiet
        # period would pin the watermark and replay forever
        bridge_store.set_watermark(target, max(newest, stop))
        grand_total += total
        windows += 1
        if total:
            log.info(
                "forward  %-28s %7d points  <= %s", key, total, format_flux_timestamp(stop)
            )
        start = stop

    if start < now:
        log.info("forward  %-28s catching up, watermark=%s", key, format_flux_timestamp(start))
    return grand_total


# ---------------------------------------------------------------- reverse


def hourly_counts_influx(client, target: bridge_store.BucketTarget, since):
    """Count retained Influx fields per hour within this target's query window."""
    org, bucket = target
    q = f"""
    from(bucket: {json.dumps(bucket)})
      |> range(start: {format_flux_timestamp(since)})
      |> filter(fn: (r) => r["_measurement"] != "")
      |> aggregateWindow(every: 1h, fn: count, createEmpty: false, timeSrc: "_start")
      |> group(columns: ["_time"])
      |> sum()
    """
    out: dict[datetime, int] = {}
    for table in client.query_api().query(q, org=org):
        for rec in table.records:
            t = rec.values.get("_time")
            if t:
                h = t.replace(minute=0, second=0, microsecond=0)
                out[h] = out.get(h, 0) + int(rec.get_value() or 0)
    return out


def influx_field_types(client, target: bridge_store.BucketTarget):
    """(measurement, field) -> python type currently held by Influx."""
    org, bucket = target
    q = f"""
    from(bucket: {json.dumps(bucket)})
      |> range(start: -30d)
      |> last()
    """
    types: dict[tuple[str, str], set[type]] = {}
    try:
        for table in client.query_api().query(q, org=org):
            for rec in table.records:
                v = rec.get_value()
                t = (
                    bool
                    if isinstance(v, bool)
                    else int
                    if isinstance(v, int)
                    else float
                    if isinstance(v, float)
                    else str
                    if isinstance(v, str)
                    else None
                )
                if t is not None:
                    types.setdefault((rec.get_measurement(), rec.get_field()), set()).add(t)
    except Exception as e:
        log.warning("field type probe failed for %s/%s: %s", org, bucket, e)
    # int wins over float: writing 42.0 into an integer field fails the batch
    return {
        k: (str if str in v else bool if bool in v else int if int in v else float)
        for k, v in types.items()
    }


def sync_reverse(client, target: bridge_store.BucketTarget):
    """Timescale -> Influx. Refills hours where Influx has fewer rows."""
    org, bucket = target
    since = datetime.now(timezone.utc) - timedelta(hours=RECONCILE_WINDOW_H)
    # Hours the forward path has not reached yet are legitimately thinner in
    # Timescale; comparing them would look like an Influx gap and cause a
    # pointless rewrite of data Influx already has.
    watermark = bridge_store.get_watermark(target)
    if watermark is None:
        return 0
    horizon = watermark - timedelta(hours=1)
    ts_counts = {
        h: n
        for h, n in bridge_store.hourly_counts_timescale(target, since).items()
        if h <= horizon
    }
    if not ts_counts:
        return 0
    ix_counts = hourly_counts_influx(client, target, since)

    # only repair hours Timescale demonstrably has more of; legacy rows written
    # by the old bridge carry device_id='unknown' and are not reconstructable,
    # so they are excluded from the repair set.
    # Only treat an hour as lost when Influx holds substantially less than
    # Timescale. Requiring exact parity never converges, because the two stores
    # do not count identically, and the hour would be rewritten every cycle.
    # Counts can include an hour that starts before the rolling window boundary.
    stored_states = bridge_store.repair_states(target, min(ts_counts))
    states = {hour: stored_states.get(hour, bridge_store.RepairState()) for hour in ts_counts}
    gaps = [
        h
        for h, n in sorted(ts_counts.items())
        if (
            states[h].in_progress
            or states[h].cursor is not None
            or (n >= REVERSE_MIN_GAP and ix_counts.get(h, 0) < n * REVERSE_LOSS_RATIO)
        )
        and (states[h].in_progress or states[h].attempts < REVERSE_MAX_ATTEMPTS)
    ]
    if len(gaps) > REVERSE_MAX_HOURS:
        log.warning(
            "reverse  %-28s %d gap hours exceeds cap %d, repairing oldest %d",
            f"{org}/{bucket}",
            len(gaps),
            REVERSE_MAX_HOURS,
            REVERSE_MAX_HOURS,
        )
        gaps = gaps[:REVERSE_MAX_HOURS]
    if not gaps:
        log.info("reverse  %-28s no gaps in last %dh", f"{org}/{bucket}", RECONCILE_WINDOW_H)
        return 0

    log.warning(
        "reverse  %-28s %d hour(s) short in Influx, repairing", f"{org}/{bucket}", len(gaps)
    )
    written = 0
    ftypes = influx_field_types(client, target)
    # Synchronous batches propagate write failures before cursor checkpoints.
    with client.write_api(write_options=SYNCHRONOUS) as wapi:
        with bridge_store.timescale_connection() as c, c.cursor() as cur:
            for hour in gaps:
                if written >= REVERSE_MAX_POINTS:
                    break
                written += repair_hour(
                    cur,
                    wapi,
                    target,
                    hour,
                    states[hour],
                    ftypes,
                    point_budget=REVERSE_MAX_POINTS - written,
                )
    log.warning(
        "reverse  %-28s wrote %d point(s) back into Influx", f"{org}/{bucket}", written
    )
    return written


def repair_hour(
    cur,
    wapi,
    target: bridge_store.BucketTarget,
    hour,
    state: bridge_store.RepairState,
    ftypes,
    *,
    point_budget: int,
):
    """Repair one hour within a point budget and return its acknowledged write count.

    The caller owns both clients. Attempts start at the first write. Checkpoints
    retain only acknowledged rows, including when a later batch fails.
    """
    written = 0
    cursor = state.cursor
    started = False
    try:
        while written < point_budget:
            limit = min(1000, point_budget - written)
            rows = bridge_store.repair_rows(cur, target, hour, cursor, limit)
            if not rows:
                if started or state.in_progress:
                    bridge_store.checkpoint_repair(target, hour, None, in_progress=False)
                break
            points = [repair_point(row, ftypes) for row in rows]
            if not started:
                bridge_store.start_repair(target, hour)
                started = True
            wapi.write(bucket=target.bucket, org=target.organization, record=points)
            written += len(points)
            cursor = bridge_store.RepairCursor(*rows[-1][:3])
            bridge_store.checkpoint_repair(target, hour, cursor)
            if len(rows) < limit:
                bridge_store.checkpoint_repair(target, hour, None, in_progress=False)
                break
    except Exception:
        if started:
            bridge_store.checkpoint_repair(target, hour, cursor, in_progress=False)
        raise
    return written


def repair_point(row, field_types):
    """Reconstruct one mirrored field using the primary's current field type."""
    stamp, device, measurement_name, value, value_text, tags = row
    measurement, field = measurement_name.rsplit(".", 1)
    point = Point(measurement)
    for key, value_tag in (tags or {}).items():
        if key not in SKIP_TAGS and value_tag is not None:
            point = point.tag(key, str(value_tag))
    point = point.tag("device_name", device)
    output = value if value is not None else (value_text or "")
    want = field_types.get((measurement, field))
    if want is bool:
        output = (
            bool(output)
            if not isinstance(output, str)
            else output.lower() in ("1", "true", "t")
        )
    elif want is int and isinstance(output, float):
        output = int(output)
    elif want is float and isinstance(output, int):
        output = float(output)
    elif want is str:
        output = str(output)
    return point.field(field, output).time(stamp)


# ---------------------------------------------------------------- main


def main():
    if not INFLUX_TOKEN or not bridge_store.PG_PASS:
        log.error("missing INFLUXDB_TOKEN or POSTGRES_PASSWORD")
        sys.exit(1)

    log.info("bidirectional bridge starting")
    log.info(
        "  buckets=%s interval=%ss reverse=%s window=%dh",
        BUCKETS or "ALL (auto-discovered)",
        SYNC_INTERVAL,
        REVERSE_ENABLED,
        RECONCILE_WINDOW_H,
    )

    for attempt in range(30):
        try:
            bridge_store.ensure_schema()
            break
        except Exception as e:
            log.warning("schema init failed (%s/30): %s", attempt + 1, e)
            time.sleep(10)
    else:
        sys.exit(1)

    while True:
        try:
            with create_influx_client() as client:
                if not client.ping():
                    log.warning("influx not reachable, skipping cycle")
                else:
                    targets = discover_targets(client)
                    log.info("cycle: %d (org, bucket) target(s)", len(targets))
                    for target in targets:
                        try:
                            sync_forward(client, target)
                        except Exception as e:
                            log.error("forward %s failed: %s", target.label, e)
                        if REVERSE_ENABLED:
                            try:
                                sync_reverse(client, target)
                            except Exception as e:
                                log.error("reverse %s failed: %s", target.label, e)
        except Exception as e:
            log.error("cycle failed: %s", e)
        time.sleep(SYNC_INTERVAL)


if __name__ == "__main__":
    main()
