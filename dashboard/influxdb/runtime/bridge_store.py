"""Own PostgreSQL rows, watermarks, and repair checkpoints for the Influx bridge.

The bridge retains synchronization policy and batch commit timing. The watchdog
reads persisted progress through this module. Each independent operation commits
or rolls back its transaction and closes its connection. Batch helpers use the
caller's cursor and leave transaction timing to the caller.
"""

import logging
import os
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from typing import NamedTuple

import psycopg2
from psycopg2.extras import execute_values


log = logging.getLogger("bridge")


PG_HOST = os.getenv("POSTGRES_HOST", "thingsboard-timescaledb")
PG_DB = os.getenv("POSTGRES_DB", "timescaledb")
PG_USER = os.getenv("POSTGRES_USER")
PG_PASS = os.getenv("POSTGRES_PASSWORD")
PG_SSLMODE = os.getenv("POSTGRES_SSLMODE", "require")


TABLE = "telemetry.bridge_points"
STATE_TABLE = "telemetry.bridge_targets"
REPAIR_TABLE = "telemetry.bridge_target_repairs"


class BucketTarget(NamedTuple):
    """An Influx destination with a human-readable label."""

    organization: str
    bucket: str

    @property
    def label(self) -> str:
        """Return the target's display label without changing its database identity."""
        return f"{self.organization}/{self.bucket}"


class RepairCursor(NamedTuple):
    """Identify the last acknowledged row in the ordered repair stream."""

    time: datetime
    device: str
    measurement: str


class RepairState(NamedTuple):
    """Retain attempt count, active-pass status, and the last acknowledged row."""

    attempts: int = 0
    in_progress: bool = False
    cursor: RepairCursor | None = None


@contextmanager
def timescale_connection():
    """Commit or roll back the transaction, then close its database connection."""
    with closing(
        psycopg2.connect(
            host=PG_HOST,
            database=PG_DB,
            user=PG_USER,
            password=PG_PASS,
            sslmode=PG_SSLMODE,
            connect_timeout=15,
        )
    ) as connection:
        with connection:
            yield connection


def ensure_schema():
    """Create target-scoped tables without changing the legacy mirror or its state."""
    with timescale_connection() as c, c.cursor() as cur:
        cur.execute("CREATE SCHEMA IF NOT EXISTS telemetry")
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS {TABLE} (
                time timestamptz NOT NULL,
                device_id text NOT NULL,
                measurement_name text NOT NULL,
                value double precision,
                value_text text,
                tags jsonb NOT NULL,
                bucket text NOT NULL,
                organization text NOT NULL,
                PRIMARY KEY (organization, bucket, time, device_id, measurement_name)
            )""")
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS {STATE_TABLE} (
                organization text NOT NULL,
                bucket text NOT NULL,
                watermark timestamptz NOT NULL,
                updated_at timestamptz NOT NULL DEFAULT now(),
                advanced_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (organization, bucket)
            )""")
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS {REPAIR_TABLE} (
                organization text NOT NULL,
                bucket text NOT NULL,
                hour timestamptz NOT NULL,
                attempts int NOT NULL DEFAULT 0,
                in_progress boolean NOT NULL DEFAULT false,
                cursor_time timestamptz,
                cursor_device text,
                cursor_measurement text,
                last_attempt timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (organization, bucket, hour)
            )""")
    log.info("target-scoped schema ready; legacy tables retained")


def get_watermark(target: BucketTarget):
    """Return this target's stored timestamp, or None before its first bootstrap."""
    with timescale_connection() as c, c.cursor() as cur:
        cur.execute(
            f"SELECT watermark FROM {STATE_TABLE} WHERE organization=%s AND bucket=%s",
            target,
        )
        row = cur.fetchone()
        return row[0] if row else None


def set_watermark(target: BucketTarget, stamp: datetime):
    """Store monotonic progress and refresh advancement time only when it increases."""
    with timescale_connection() as c, c.cursor() as cur:
        cur.execute(
            f"""
            INSERT INTO {STATE_TABLE} (organization, bucket, watermark)
            VALUES (%s,%s,%s)
            ON CONFLICT (organization, bucket) DO UPDATE SET
              watermark=GREATEST({STATE_TABLE}.watermark, EXCLUDED.watermark),
              updated_at=now(),
              advanced_at=CASE WHEN EXCLUDED.watermark > {STATE_TABLE}.watermark
                THEN now() ELSE {STATE_TABLE}.advanced_at END
            """,
            (*target, stamp),
        )


INSERT_SQL = f"""
INSERT INTO {TABLE}
(time, device_id, measurement_name, value, value_text, tags, bucket, organization)
VALUES %s
ON CONFLICT (organization, bucket, time, device_id, measurement_name) DO NOTHING
"""


def flush(cur, rows):
    """Insert pending rows without overwriting existing identities and return an empty batch.

    The caller owns the cursor and decides when to commit.
    """
    if rows:
        execute_values(cur, INSERT_SQL, rows, page_size=1000)
    return []


def hourly_counts_timescale(target: BucketTarget, since):
    """Count target rows since the supplied time, excluding unknown device identities."""
    with timescale_connection() as c, c.cursor() as cur:
        cur.execute(
            f"""
            SELECT date_trunc('hour', time) h, count(*)
            FROM {TABLE}
            WHERE time >= %s AND organization = %s AND bucket = %s AND device_id <> 'unknown'
            GROUP BY 1
            """,
            (since, *target),
        )
        return {r[0]: int(r[1]) for r in cur.fetchall()}


def repair_states(target: BucketTarget, since) -> dict[datetime, RepairState]:
    """Read all attempt and cursor state for this target's reconciliation window."""
    with timescale_connection() as c, c.cursor() as cur:
        cur.execute(
            f"""SELECT hour, attempts, in_progress,
                       cursor_time, cursor_device, cursor_measurement
            FROM {REPAIR_TABLE} WHERE organization=%s AND bucket=%s AND hour >= %s""",
            (*target, since),
        )
        return {
            row[0]: RepairState(
                attempts=row[1],
                in_progress=row[2],
                cursor=RepairCursor(*row[3:]) if row[3] is not None else None,
            )
            for row in cur.fetchall()
        }


def start_repair(target: BucketTarget, hour):
    """Count a new attempt immediately before its first write; resume capped attempts."""
    with timescale_connection() as c, c.cursor() as cur:
        cur.execute(
            f"""INSERT INTO {REPAIR_TABLE} (organization, bucket, hour, attempts, in_progress)
            VALUES (%s,%s,%s,1,true)
            ON CONFLICT (organization, bucket, hour) DO UPDATE SET
              attempts={REPAIR_TABLE}.attempts
                + CASE WHEN {REPAIR_TABLE}.in_progress THEN 0 ELSE 1 END,
              in_progress=true, last_attempt=now()""",
            (*target, hour),
        )


def checkpoint_repair(
    target: BucketTarget, hour, cursor: RepairCursor | None, *, in_progress=True
):
    """Persist only acknowledged writes; a capped pass resumes after its last row."""
    with timescale_connection() as c, c.cursor() as cur:
        cur.execute(
            f"""UPDATE {REPAIR_TABLE} SET
            cursor_time=%s, cursor_device=%s, cursor_measurement=%s, in_progress=%s
            WHERE organization=%s AND bucket=%s AND hour=%s""",
            (*(cursor or (None, None, None)), in_progress, *target, hour),
        )


def repair_rows(cur, target: BucketTarget, hour, cursor: RepairCursor | None, limit: int):
    """Read an ordered repair page after the last acknowledged row.

    The hour includes its start and excludes its end. Unknown device identities
    and measurements without a field suffix cannot be reconstructed and are excluded.
    The caller owns the cursor and its transaction.
    """
    after = "AND (time, device_id, measurement_name) > (%s,%s,%s)" if cursor else ""
    cur.execute(
        f"""SELECT time, device_id, measurement_name,
               value, value_text, tags
        FROM {TABLE}
        WHERE organization=%s AND bucket=%s AND time >= %s AND time < %s
          AND device_id <> 'unknown'
          AND position('.' in measurement_name) > 0
          {after}
        ORDER BY time, device_id, measurement_name LIMIT %s""",
        (*target, hour, hour + timedelta(hours=1), *(cursor or ()), limit),
    )
    return cur.fetchall()


def progress_states():
    """Return watermark, update, and advancement times keyed by target identity.

    The watchdog uses all three timestamps to distinguish catch-up from a stall.
    """
    with timescale_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT organization, bucket, watermark, updated_at, advanced_at "
            f"FROM {STATE_TABLE}"
        )
        return {(row[0], row[1]): row[2:] for row in cursor.fetchall()}
