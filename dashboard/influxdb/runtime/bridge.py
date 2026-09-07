#!/usr/bin/env python3
"""
Bidirectional InfluxDB <-> TimescaleDB bridge.

Forward  (influx -> timescale): mirrors new Influx points into Timescale.
Reverse  (timescale -> influx): refills Influx windows that are missing rows
                                relative to Timescale (e.g. after an Influx
                                data-loss / restore event).

Replaces the previous one-way bridge, which mapped every point to
device_id='unknown' and used the field name as measurement_name. Because the
Timescale primary key is (time, device_id, measurement_name), that collapsed
every device into one key space and silently dropped the collisions via
ON CONFLICT DO NOTHING. Mapping here is:

    device_id        <- the "device_name" tag  (falls back to dev_eui)
    measurement_name <- "<_measurement>.<_field>"

which is unique per device per field per timestamp.
"""

import os
import sys
import time
import logging
from datetime import datetime, timedelta, timezone

import psycopg2
from psycopg2.extras import execute_values, Json
from influxdb_client import InfluxDBClient, Point, WriteOptions

# ---------------------------------------------------------------- config

INFLUX_URL = os.getenv("INFLUXDB_URL", "http://nrp-thingsboard-influxdb-influxdb2:80")
INFLUX_TOKEN = os.getenv("INFLUXDB_TOKEN")
INFLUX_ORG = os.getenv("INFLUXDB_ORG", "Iron Horse Vineyards")
# Empty (the default) means: discover every org and every bucket on the server,
# so a new org or bucket added by any user is mirrored without a config change.
BUCKETS = [b.strip() for b in os.getenv("INFLUXDB_BUCKETS", "").split(",") if b.strip()]
# influx-internal buckets carry task/monitor noise, not user telemetry
SKIP_BUCKETS = {"_monitoring", "_tasks"}

PG_HOST = os.getenv("POSTGRES_HOST", "thingsboard-timescaledb")
PG_DB = os.getenv("POSTGRES_DB", "timescaledb")
PG_USER = os.getenv("POSTGRES_USER")
PG_PASS = os.getenv("POSTGRES_PASSWORD")
PG_SSLMODE = os.getenv("POSTGRES_SSLMODE", "require")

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

TABLE = "telemetry.device_telemetry"
STATE_TABLE = "telemetry.bridge_state"
REPAIR_TABLE = "telemetry.bridge_repairs"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-5s %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("bridge")


def pg():
    return psycopg2.connect(
        host=PG_HOST,
        database=PG_DB,
        user=PG_USER,
        password=PG_PASS,
        sslmode=PG_SSLMODE,
        connect_timeout=15,
    )


def influx():
    return InfluxDBClient(url=INFLUX_URL, token=INFLUX_TOKEN, org=INFLUX_ORG, timeout=120_000)


def discover(client):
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
                targets.append((org.name, b.name))
            if len(found) < page:
                break
            offset += page
    return targets


# ---------------------------------------------------------------- schema


def ensure_schema():
    """Additive only - never drops or rewrites existing rows."""
    with pg() as c, c.cursor() as cur:
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS {STATE_TABLE} (
                bucket      text PRIMARY KEY,
                direction   text NOT NULL DEFAULT 'forward',
                watermark   timestamptz,
                updated_at  timestamptz NOT NULL DEFAULT now()
            )""")
        # non-numeric payloads (e.g. SDI-12 data_sum strings) have no home in
        # the double precision "value" column; keep them instead of dropping.
        cur.execute(f"ALTER TABLE {TABLE} ADD COLUMN IF NOT EXISTS value_text text")
        cur.execute(f"ALTER TABLE {TABLE} ADD COLUMN IF NOT EXISTS bucket text")
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS {REPAIR_TABLE} (
                bucket       text        NOT NULL,
                hour         timestamptz NOT NULL,
                attempts     int         NOT NULL DEFAULT 0,
                last_attempt timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (bucket, hour)
            )""")
        c.commit()
    log.info("schema ready")


def get_watermark(key, bucket, direction="forward"):
    with pg() as c, c.cursor() as cur:
        cur.execute(
            f"SELECT watermark FROM {STATE_TABLE} WHERE bucket=%s AND direction=%s",
            (key, direction),
        )
        row = cur.fetchone()
        if row and row[0]:
            return row[0]
        # First run for this bucket: resume from what Timescale already holds.
        # Deliberately not filtered by bucket - "bucket" is a recently added
        # column with no index, so filtering on it forces a full scan of every
        # chunk and takes a lock long enough to stall the rest of the bridge.
        # The time index makes the unfiltered max instant, and the worst case
        # is re-reading a little data, which the upsert absorbs.
        cur.execute(f"SELECT max(time) FROM {TABLE}")
        row = cur.fetchone()
        return (row and row[0]) or datetime.now(timezone.utc) - timedelta(hours=1)


def set_watermark(key, ts, direction="forward"):
    with pg() as c, c.cursor() as cur:
        cur.execute(
            f"""
            INSERT INTO {STATE_TABLE} (bucket, direction, watermark, updated_at)
            VALUES (%s,%s,%s,now())
            ON CONFLICT (bucket) DO UPDATE
              SET watermark=EXCLUDED.watermark, updated_at=now()
            """,
            (key, direction, ts),
        )
        c.commit()


# ---------------------------------------------------------------- mapping

SKIP_TAGS = {"result", "table", "_start", "_stop", "_time", "_measurement", "_field", "_value"}


def record_to_row(rec, bucket):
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

    return (rec.get_time(), device, measurement, num, txt, Json(tags), bucket)


INSERT_SQL = f"""
INSERT INTO {TABLE} (time, device_id, measurement_name, value, value_text, tags, bucket)
VALUES %s
ON CONFLICT (time, device_id, measurement_name) DO NOTHING
"""


def flush(cur, rows):
    if rows:
        execute_values(cur, INSERT_SQL, rows, page_size=1000)
    return []


# ---------------------------------------------------------------- forward


def _fmt(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sync_forward(client, org, bucket):
    """Influx -> Timescale, incremental from the stored watermark.

    Walks forward in bounded time windows and commits the watermark after each
    one. Catching up after an outage can span days of a multi-million-point
    bucket, and pulling that as a single Flux range exhausts memory and makes
    no progress if it is interrupted.
    """
    key = f"{org}/{bucket}"
    start = get_watermark(key, bucket) - timedelta(seconds=FORWARD_OVERLAP_S)
    now = datetime.now(timezone.utc)
    grand_total, windows = 0, 0

    while start < now and windows < MAX_WINDOWS_PER_CYCLE:
        stop = min(start + timedelta(minutes=FORWARD_WINDOW_MIN), now)
        q = f'''
        from(bucket: "{bucket}")
          |> range(start: {_fmt(start)}, stop: {_fmt(stop)})
          |> filter(fn: (r) => r["_measurement"] != "")
        '''
        total, newest = 0, start
        rows = []
        with pg() as c, c.cursor() as cur:
            for table in client.query_api().query(q, org=org):
                for rec in table.records:
                    row = record_to_row(rec, bucket)
                    rows.append(row)
                    if row[0] and row[0] > newest:
                        newest = row[0]
                    total += 1
                    if len(rows) >= BATCH_SIZE:
                        rows = flush(cur, rows)
                        c.commit()
            flush(cur, rows)
            c.commit()

        # advance past the window even when it was empty, otherwise a quiet
        # period would pin the watermark and replay forever
        set_watermark(key, max(newest, stop))
        grand_total += total
        windows += 1
        if total:
            log.info("forward  %-28s %7d points  <= %s", key, total, _fmt(stop))
        start = stop

    if start < now:
        log.info("forward  %-28s catching up, watermark=%s", key, _fmt(start))
    return grand_total


# ---------------------------------------------------------------- reverse


def hourly_counts_influx(client, org, bucket, since):
    q = f'''
    from(bucket: "{bucket}")
      |> range(start: {since.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
      |> filter(fn: (r) => r["_measurement"] != "")
      |> aggregateWindow(every: 1h, fn: count, createEmpty: false, timeSrc: "_start")
      |> group(columns: ["_time"])
      |> sum()
    '''
    out = {}
    for table in client.query_api().query(q, org=org):
        for rec in table.records:
            t = rec.values.get("_time")
            if t:
                h = t.replace(minute=0, second=0, microsecond=0)
                out[h] = out.get(h, 0) + int(rec.get_value() or 0)
    return out


def hourly_counts_timescale(bucket, since):
    with pg() as c, c.cursor() as cur:
        cur.execute(
            f"""
            SELECT date_trunc('hour', time) h, count(*)
            FROM {TABLE}
            WHERE time >= %s AND bucket = %s AND device_id <> 'unknown'
            GROUP BY 1
            """,
            (since, bucket),
        )
        return {r[0]: int(r[1]) for r in cur.fetchall()}


def repair_count(bucket, hour):
    with pg() as c, c.cursor() as cur:
        cur.execute(
            f"SELECT attempts FROM {REPAIR_TABLE} WHERE bucket=%s AND hour=%s", (bucket, hour)
        )
        row = cur.fetchone()
        return row[0] if row else 0


def note_repair(bucket, hour):
    with pg() as c, c.cursor() as cur:
        cur.execute(
            f"""
            INSERT INTO {REPAIR_TABLE} (bucket, hour, attempts, last_attempt)
            VALUES (%s,%s,1,now())
            ON CONFLICT (bucket, hour) DO UPDATE
              SET attempts = {REPAIR_TABLE}.attempts + 1, last_attempt = now()
            """,
            (bucket, hour),
        )
        c.commit()


def influx_field_types(client, org, bucket):
    """(measurement, field) -> python type currently held by Influx."""
    q = f"""
    from(bucket: "{bucket}")
      |> range(start: -30d)
      |> last()
    """
    types = {}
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


def sync_reverse(client, org, bucket):
    """Timescale -> Influx. Refills hours where Influx has fewer rows."""
    since = datetime.now(timezone.utc) - timedelta(hours=RECONCILE_WINDOW_H)
    # Hours the forward path has not reached yet are legitimately thinner in
    # Timescale; comparing them would look like an Influx gap and cause a
    # pointless rewrite of data Influx already has.
    horizon = get_watermark(f"{org}/{bucket}", bucket) - timedelta(hours=1)
    ts_counts = {
        h: n for h, n in hourly_counts_timescale(bucket, since).items() if h <= horizon
    }
    if not ts_counts:
        return 0
    ix_counts = hourly_counts_influx(client, org, bucket, since)

    # only repair hours Timescale demonstrably has more of; legacy rows written
    # by the old bridge carry device_id='unknown' and are not reconstructable,
    # so they are excluded from the repair set.
    # Only treat an hour as lost when Influx holds substantially less than
    # Timescale. Requiring exact parity never converges, because the two stores
    # do not count identically, and the hour would be rewritten every cycle.
    gaps = [
        h
        for h, n in sorted(ts_counts.items())
        if n >= REVERSE_MIN_GAP
        and ix_counts.get(h, 0) < n * REVERSE_LOSS_RATIO
        and repair_count(bucket, h) < REVERSE_MAX_ATTEMPTS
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
    ftypes = influx_field_types(client, org, bucket)
    wapi = client.write_api(write_options=WriteOptions(batch_size=1000, flush_interval=5000))
    with pg() as c, c.cursor() as cur:
        for h in gaps:
            note_repair(bucket, h)
            cur.execute(
                f"""
                SELECT time, device_id, measurement_name, value, value_text, tags
                FROM {TABLE}
                WHERE time >= %s AND time < %s AND bucket = %s
                  AND device_id <> 'unknown'
                """,
                (h, h + timedelta(hours=1), bucket),
            )
            if written >= REVERSE_MAX_POINTS:
                log.warning(
                    "reverse  %-28s hit %d point cap, deferring rest",
                    f"{org}/{bucket}",
                    REVERSE_MAX_POINTS,
                )
                break
            for t, dev, mname, val, vtext, tags in cur:
                if "." not in mname:
                    continue  # legacy row, field name not recoverable
                meas, field = mname.rsplit(".", 1)
                p = Point(meas)
                for k, v in (tags or {}).items():
                    if k not in SKIP_TAGS and v is not None:
                        p = p.tag(k, str(v))
                p = p.tag("device_name", dev)
                out = val if val is not None else (vtext or "")
                want = ftypes.get((meas, field))
                if want is bool:
                    out = (
                        bool(out)
                        if not isinstance(out, str)
                        else out.lower() in ("1", "true", "t")
                    )
                elif want is int and isinstance(out, float):
                    out = int(out)
                elif want is float and isinstance(out, int):
                    out = float(out)
                elif want is str:
                    out = str(out)
                p = p.field(field, out)
                p = p.time(t)
                wapi.write(bucket=bucket, org=org, record=p)
                written += 1
    wapi.close()
    log.warning(
        "reverse  %-28s wrote %d point(s) back into Influx", f"{org}/{bucket}", written
    )
    return written


# ---------------------------------------------------------------- main


def main():
    if not INFLUX_TOKEN or not PG_PASS:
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
            ensure_schema()
            break
        except Exception as e:
            log.warning("schema init failed (%s/30): %s", attempt + 1, e)
            time.sleep(10)
    else:
        sys.exit(1)

    while True:
        try:
            with influx() as client:
                if not client.ping():
                    log.warning("influx not reachable, skipping cycle")
                else:
                    targets = discover(client)
                    log.info("cycle: %d (org, bucket) target(s)", len(targets))
                    for org, b in targets:
                        try:
                            sync_forward(client, org, b)
                        except Exception as e:
                            log.error("forward %s/%s failed: %s", org, b, e)
                        if REVERSE_ENABLED:
                            try:
                                sync_reverse(client, org, b)
                            except Exception as e:
                                log.error("reverse %s/%s failed: %s", org, b, e)
        except Exception as e:
            log.error("cycle failed: %s", e)
        time.sleep(SYNC_INTERVAL)


if __name__ == "__main__":
    main()
