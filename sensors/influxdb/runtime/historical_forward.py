#!/usr/bin/env python3
"""Plan, apply and verify a bounded additive historical Influx-to-Timescale repair.

The existing bridge owns mapping and inserts. This tool freezes one source cohort,
rejects ambiguous identities, verifies existing rows, and commits checked batches.
It never writes Influx, bridge watermarks, reverse-repair state, or schema.
"""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
from typing import TYPE_CHECKING

from influxdb_client import InfluxDBClient
import psycopg2
from psycopg2.extras import Json, execute_values

if TYPE_CHECKING or __package__:
    from sensors.influxdb.runtime import bridge_mapping, bridge_store
else:
    import bridge_mapping
    import bridge_store


TABLE = "telemetry.bridge_points"


def _stamp(value):
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("Timestamp requires an explicit timezone")
    return result.astimezone(timezone.utc)


def plan_digest(plan):
    """Hash complete plan contents, including preserved existing-row identities."""
    return hashlib.sha256(
        json.dumps(plan, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def _binding(connection):
    info = connection.info
    return {"host": info.host, "port": info.port, "database": info.dbname, "user": info.user}


def _sql_row(row):
    return (_stamp(row[0]), *row[1:5], Json(row[5]), *row[6:])


def _validate(plan, connection, expected_sha256=None):
    if expected_sha256 is not None and plan_digest(plan) != expected_sha256:
        raise ValueError("Plan hash does not match the qualified snapshot")
    if plan.get("version") != 1 or plan["database"] != _binding(connection):
        raise ValueError("Plan database binding or version does not match")
    start, stop = _stamp(plan["start"]), _stamp(plan["stop"])
    if not timedelta(0) < stop - start <= timedelta(days=1):
        raise ValueError("Repair interval must span at most one day")
    identities = set()
    for row in plan["rows"]:
        if len(row) != 8 or row[6:] != [plan["bucket"], plan["organization"]]:
            raise ValueError("Row target does not match the plan")
        if not start <= _stamp(row[0]) < stop or row[1] in ("", "unknown"):
            raise ValueError("Row time or device identity is outside the plan")
        if not row[2] or not isinstance(row[5], dict):
            raise ValueError("Row measurement or tags are invalid")
        if row[3] is not None and not math.isfinite(row[3]):
            raise ValueError("Nonfinite numeric values require separate qualification")
        key = (_stamp(row[0]), *row[1:3])
        if key in identities:
            raise ValueError("Source mapping collision")
        identities.add(key)
    present = plan["present_indices"]
    if len(set(present)) != len(present) or any(
        not isinstance(i, int) or not 0 <= i < len(plan["rows"]) for i in present
    ):
        raise ValueError("Invalid preserved-row indices")
    if not plan["rows"]:
        raise ValueError("Empty source cohort cannot qualify a repair")


def _existing(connection, rows):
    """Probe exact primary keys instead of scanning every chunk in an old hour."""
    found = {}
    for offset in range(0, len(rows), 100):
        pending = rows[offset : offset + 100]
        keys = [
            (offset + i, _stamp(row[0]), row[1], row[2], row[6], row[7])
            for i, row in enumerate(pending)
        ]
        with connection.cursor() as cursor:
            execute_values(
                cursor,
                f"""SELECT k.ordinal,p.time,p.value,p.value_text,p.tags
                FROM (VALUES %s) AS k(ordinal,stamp,device,measurement,bucket,organization)
                LEFT JOIN LATERAL (
                  SELECT time,value,value_text,tags FROM {TABLE}
                  WHERE organization=k.organization AND bucket=k.bucket
                    AND time=k.stamp::timestamptz AND device_id=k.device
                    AND measurement_name=k.measurement LIMIT 1
                ) p ON true""",
                keys,
                page_size=len(keys),
            )
            for index, stamp, number, text, tags in cursor.fetchall():
                if stamp is not None:
                    found[index] = [number, text, tags]
    return found


def _compare(connection, plan):
    existing = _existing(connection, plan["rows"])
    conflicts = [i for i, values in existing.items() if values != plan["rows"][i][3:6]]
    if conflicts:
        raise ValueError(
            f"Existing value or tag conflict at {len(conflicts)} source identities"
        )
    return existing


def create_plan(client, connection, target, start, stop, *, window_minutes=5, max_rows=50000):
    """Freeze mapped source values and check their existing SQL counterparts.

    Source values cross the CSV transport as JSON. Decoding occurs before the
    ordinary bridge mapping, preserving control characters and scalar types.
    Duplicate mapped identities fail, including equal-valued tag collisions.
    """
    if start.tzinfo is None or stop.tzinfo is None:
        raise ValueError("Repair times require explicit timezones")
    if not timedelta(0) < stop - start <= timedelta(days=1):
        raise ValueError("Repair interval must span at most one day")
    if not 1 <= window_minutes <= 60 or not 1 <= max_rows <= 50000:
        raise ValueError("Invalid source window or row budget")
    rows = []
    left = start
    while left < stop:
        right = min(left + timedelta(minutes=window_minutes), stop)
        query = (
            'import "json"\nfrom(bucket: '
            + json.dumps(target.bucket)
            + ")"
            + " |> range(start: time(v:"
            + json.dumps(left.isoformat())
            + "), stop: time(v:"
            + json.dumps(right.isoformat())
            + "))"
            + ' |> filter(fn:(r)=>r["_measurement"] != "")'
            + " |> map(fn:(r)=>({r with _value:string(v:json.encode(v:r._value))}))"
        )
        stream = client.query_api().query_stream(query, org=target.organization)
        try:
            for source in stream:
                item = copy.copy(source)
                item.values = dict(source.values)
                item.values["_value"] = json.loads(source.get_value())
                mapped = bridge_mapping.record_to_row(item, target)
                rows.append(
                    [mapped[0].isoformat(), *mapped[1:5], mapped[5].adapted, *mapped[6:]]
                )
                if len(rows) > max_rows:
                    raise ValueError("Source row budget exceeded")
        finally:
            close = getattr(stream, "close", None)
            if close is not None:
                close()
        left = right
    rows.sort(key=lambda row: row[:3])
    plan = {
        "version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "database": _binding(connection),
        "organization": target.organization,
        "bucket": target.bucket,
        "start": start.isoformat(),
        "stop": stop.isoformat(),
        "mapping": "bridge_mapping.record_to_row; PostgreSQL microsecond timestamp contract",
        "rows": rows,
        "present_indices": [],
    }
    _validate(plan, connection)
    existing = _compare(connection, plan)
    connection.rollback()
    plan["present_indices"] = sorted(existing)
    plan["counts"] = {
        "source": len(rows),
        "present": len(existing),
        "missing": len(rows) - len(existing),
    }
    return plan


def verify_plan(connection, plan, *, expected_sha256):
    """Compare every frozen identity, value and tag against the current target."""
    _validate(plan, connection, expected_sha256)
    try:
        existing = _compare(connection, plan)
        return {
            "source": len(plan["rows"]),
            "present": len(existing),
            "remaining_missing": len(plan["rows"]) - len(existing),
        }
    finally:
        connection.rollback()


def apply_plan(connection, plan, *, expected_sha256, batch_size=100):
    """Insert only planned missing identities and verify each batch before commit.

    A conflicting concurrent row aborts the current batch without overwriting it.
    Earlier verified batches remain committed, so the same plan can safely retry.
    """
    _validate(plan, connection, expected_sha256)
    if not 1 <= batch_size <= 1000:
        raise ValueError("Batch size must contain 1 to 1000 rows")
    inserted = 0
    try:
        existing = _compare(connection, plan)
        if not set(plan["present_indices"]).issubset(existing):
            raise ValueError("A preserved existing identity disappeared")
        pending = [i for i in range(len(plan["rows"])) if i not in existing]
        connection.rollback()
        for offset in range(0, len(pending), batch_size):
            batch = [plan["rows"][i] for i in pending[offset : offset + batch_size]]
            with connection.cursor() as cursor:
                bridge_store.flush(cursor, [_sql_row(row) for row in batch])
                count = cursor.rowcount
            current = _existing(connection, batch)
            if len(current) != len(batch) or any(
                current[i] != row[3:6] for i, row in enumerate(batch)
            ):
                raise ValueError("Concurrent value or tag conflict during repair")
            connection.commit()
            inserted += count
        verified = verify_plan(connection, plan, expected_sha256=expected_sha256)
        if verified["remaining_missing"]:
            raise ValueError("Repair readback still has missing identities")
        return {**verified, "inserted": inserted, "plan_sha256": expected_sha256}
    except BaseException:
        connection.rollback()
        raise


def _connect(*, readonly):
    connection = psycopg2.connect(
        host=os.environ["POSTGRES_HOST"],
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        sslmode=os.getenv("POSTGRES_SSLMODE", "require"),
        connect_timeout=3,
        options="-c statement_timeout=5000 -c lock_timeout=100",
    )
    connection.set_session(readonly=readonly)
    return connection


def main(argv=None):
    """Run explicit plan, apply or read-only verify commands without schema setup."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    prepare = commands.add_parser("plan")
    prepare.add_argument("--organization", required=True)
    prepare.add_argument("--bucket", required=True)
    prepare.add_argument("--start", required=True, type=_stamp)
    prepare.add_argument("--stop", required=True, type=_stamp)
    prepare.add_argument("--window-minutes", type=int, default=5)
    prepare.add_argument("--max-rows", type=int, default=50000)
    prepare.add_argument("--plan", required=True, type=Path)
    for action in ["apply", "verify"]:
        command = commands.add_parser(action)
        command.add_argument("--plan", required=True, type=Path)
        command.add_argument("--sha256", required=True)
        if action == "apply":
            command.add_argument("--batch-size", type=int, default=100)
    args = parser.parse_args(argv)
    connection = _connect(readonly=args.action != "apply")
    try:
        if args.action == "plan":
            with InfluxDBClient(
                url=os.environ["INFLUXDB_URL"],
                token=os.environ["INFLUXDB_TOKEN"],
                timeout=30000,
            ) as client:
                plan = create_plan(
                    client,
                    connection,
                    bridge_store.BucketTarget(args.organization, args.bucket),
                    args.start,
                    args.stop,
                    window_minutes=args.window_minutes,
                    max_rows=args.max_rows,
                )
            with args.plan.open("x", encoding="utf-8") as output:
                os.fchmod(output.fileno(), 0o600)
                output.write(json.dumps(plan, sort_keys=True, allow_nan=False) + "\n")
                output.flush()
                os.fsync(output.fileno())
            result = {**plan["counts"], "plan_sha256": plan_digest(plan)}
        else:
            plan = json.loads(args.plan.read_text())
            if args.action == "apply":
                result = apply_plan(
                    connection, plan, expected_sha256=args.sha256, batch_size=args.batch_size
                )
            else:
                result = verify_plan(connection, plan, expected_sha256=args.sha256)
        print(json.dumps(result, sort_keys=True))
        return int(bool(result.get("remaining_missing", 0)))
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
