#!/usr/bin/env python3
"""Replay canonical primary Influx device rows through native replication."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
import io
import json
import math
import os
from pathlib import Path
import re
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from scripts.json_helpers import write_json


DEFAULT_ORG = "Iron Horse Vineyards"
DEFAULT_BUCKET = "ihv"
TAG_KEYS = ("application_name", "dev_eui", "device_name", "dr", "f_port", "frequency")
_RFC3339 = re.compile(
    r"^(?P<seconds>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})"
    r"(?:\.(?P<fraction>\d{1,9}))?Z$"
)


def _timestamp_ns(value: str) -> int:
    """Parse an RFC 3339 timestamp without losing nanosecond precision."""

    match = _RFC3339.fullmatch(value)
    if match is None:
        raise ValueError(f"invalid RFC 3339 nanosecond timestamp: {value!r}")
    seconds = datetime.strptime(match.group("seconds"), "%Y-%m-%dT%H:%M:%S").replace(
        tzinfo=timezone.utc
    )
    fraction = (match.group("fraction") or "").ljust(9, "0")
    return int(seconds.timestamp()) * 1_000_000_000 + int(fraction or "0")


def _escape_measurement(value: str) -> str:
    return value.replace("\\", "\\\\").replace(",", "\\,").replace(" ", "\\ ")


def _escape_tag(value: str) -> str:
    return (
        value.replace("\\", "\\\\").replace(",", "\\,").replace("=", "\\=").replace(" ", "\\ ")
    )


def _escape_field_key(value: str) -> str:
    return _escape_tag(value)


def _field_literal(kind: str, value: str) -> str:
    """Render a Flux-exported value with its original Influx field type."""

    if kind == "string":
        return json.dumps(value, ensure_ascii=False)
    if kind == "boolean":
        if value not in {"true", "false"}:
            raise ValueError(f"invalid boolean field value: {value!r}")
        return value
    if kind == "integer":
        return f"{int(value)}i"
    if kind == "unsigned":
        number = int(value)
        if number < 0:
            raise ValueError(f"invalid unsigned field value: {value!r}")
        return f"{number}u"
    if kind == "float":
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"invalid finite float field value: {value!r}")
        return value
    raise ValueError(f"unsupported Influx field type: {kind!r}")


def line_protocol(row: dict[str, str]) -> str:
    """Rebuild one canonical row from the typed Flux projection."""

    tags = [f"{_escape_tag(key)}={_escape_tag(row[key])}" for key in TAG_KEYS if row.get(key)]
    measurement = _escape_measurement(row["measurement"])
    series = ",".join([measurement, *tags])
    field = _escape_field_key(row["field"])
    value = _field_literal(row["value_type"], row["value_text"])
    return f"{series} {field}={value} {_timestamp_ns(row['timestamp'])}"


def _flux_query(start: datetime, stop: datetime, bucket: str) -> str:
    start_text = start.isoformat().replace("+00:00", "Z")
    stop_text = stop.isoformat().replace("+00:00", "Z")
    tags = ",\n        ".join(
        f'{key}: if exists r.{key} then r.{key} else ""' for key in TAG_KEYS
    )
    return f"""import "strings"
import "types"

from(bucket: {json.dumps(bucket)})
  |> range(start: {start_text}, stop: {stop_text})
  |> filter(fn: (r) => strings.hasPrefix(v: r._measurement, prefix: "device_"))
  |> map(fn: (r) => ({{
        measurement: r._measurement,
        field: r._field,
        timestamp: string(v: r._time),
        value_text: string(v: r._value),
        value_type: if types.isType(v: r._value, type: "float") then "float"
          else if types.isType(v: r._value, type: "string") then "string"
          else if types.isType(v: r._value, type: "bool") then "boolean"
          else if types.isType(v: r._value, type: "int") then "integer"
          else if types.isType(v: r._value, type: "uint") then "unsigned"
          else "unsupported",
        {tags}
    }}))
  |> group()"""


def _rows(
    base_url: str, token: str, org: str, bucket: str, start: datetime, stop: datetime
) -> Any:
    body = json.dumps(
        {
            "query": _flux_query(start, stop, bucket),
            "type": "flux",
            "dialect": {"annotations": [], "header": True, "delimiter": ","},
        }
    ).encode()
    request = Request(
        f"{base_url.rstrip('/')}/api/v2/query?{urlencode({'org': org})}",
        data=body,
        headers={
            "Authorization": f"Token {token}",
            "Content-Type": "application/json",
            "Accept": "text/csv",
        },
        method="POST",
    )
    with urlopen(request, timeout=600) as response:
        yield from csv.DictReader(io.TextIOWrapper(response, encoding="utf-8", newline=""))


def _write(base_url: str, token: str, org: str, bucket: str, lines: list[str]) -> int:
    query = urlencode({"org": org, "bucket": bucket, "precision": "ns"})
    request = Request(
        f"{base_url.rstrip('/')}/api/v2/write?{query}",
        data=("\n".join(lines) + "\n").encode(),
        headers={
            "Authorization": f"Token {token}",
            "Content-Type": "text/plain; charset=utf-8",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=120) as response:
            response.read()
            return response.status
    except HTTPError as error:
        message = error.read().decode(errors="replace")[:500]
        raise ValueError(f"Influx replay write returned {error.code}: {message}") from error


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--influx-url", default="http://127.0.0.1:18086")
    parser.add_argument("--influx-token-env", default="INFLUXDB_TOKEN")
    parser.add_argument("--org", default=DEFAULT_ORG)
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--batch-lines", type=int, default=5_000)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        token = os.getenv(args.influx_token_env, "")
        if not token:
            raise ValueError(f"{args.influx_token_env} is required")
        if args.batch_lines < 1:
            raise ValueError("batch-lines must be positive")
        start = _parse_time(args.start)
        end = _parse_time(args.end)
        if end <= start:
            raise ValueError("end must be after start")

        counts: Counter[str] = Counter()
        statuses: Counter[int] = Counter()
        batch: list[str] = []
        cursor = start
        while cursor < end:
            stop = min(cursor + timedelta(days=1), end)
            before = counts["point_count"]
            print(
                f"replaying {cursor.isoformat()} through {stop.isoformat()}",
                flush=True,
            )
            for row in _rows(args.influx_url, token, args.org, args.bucket, cursor, stop):
                batch.append(line_protocol(row))
                counts["point_count"] += 1
                counts[f"measurement:{row['measurement']}"] += 1
                counts[f"type:{row['value_type']}"] += 1
                if args.apply and len(batch) >= args.batch_lines:
                    status = _write(args.influx_url, token, args.org, args.bucket, batch)
                    statuses[status] += 1
                    batch = []
            print(
                f"projected {counts['point_count'] - before} points for this window",
                flush=True,
            )
            cursor = stop
        if args.apply and batch:
            status = _write(args.influx_url, token, args.org, args.bucket, batch)
            statuses[status] += 1

        report: dict[str, Any] = {
            "schema_version": 1,
            "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "apply": args.apply,
            "window_start": start.isoformat().replace("+00:00", "Z"),
            "window_end": end.isoformat().replace("+00:00", "Z"),
            "point_count": counts["point_count"],
            "measurements": {
                key.removeprefix("measurement:"): value
                for key, value in sorted(counts.items())
                if key.startswith("measurement:")
            },
            "value_types": {
                key.removeprefix("type:"): value
                for key, value in sorted(counts.items())
                if key.startswith("type:")
            },
            "write_http_statuses": {
                str(status): value for status, value in sorted(statuses.items())
            },
            "token_in_report": False,
        }
        write_json(args.report, report, create_parents=True, sort_keys=True)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    except (HTTPError, URLError, OSError, ValueError) as error:
        print(f"Influx device-window replay failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
