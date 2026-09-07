#!/usr/bin/env python3
"""Replay canonical primary Influx device rows through native replication."""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import sys
from typing import Any
from urllib.error import HTTPError, URLError

from dashboard.influxdb.fleet_backfill_influx import DEFAULT_BUCKET, DEFAULT_ORG
from dashboard.influxdb.line_protocol import escape_measurement, escape_tag
from dashboard.influxdb.query_transport import stream_flux_csv_rows
from dashboard.influxdb.write_transport import write_bucket_lines
from scripts.environment import required_raw_env
from scripts.json_helpers import emit_json_report
from scripts.incluster_runtime import require_incluster_runtime
from scripts.time_helpers import (
    format_aware_rfc3339,
    parse_aware_rfc3339_utc,
    parse_rfc3339_ns,
    utc_now_iso,
)


TAG_KEYS = ("application_name", "dev_eui", "device_name", "dr", "f_port", "frequency")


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
        float_number = float(value)
        if not math.isfinite(float_number):
            raise ValueError(f"invalid finite float field value: {value!r}")
        return value
    raise ValueError(f"unsupported Influx field type: {kind!r}")


def line_protocol(row: dict[str, str]) -> str:
    """Rebuild one canonical row from the typed Flux projection."""

    tags = [f"{escape_tag(key)}={escape_tag(row[key])}" for key in TAG_KEYS if row.get(key)]
    measurement = escape_measurement(row["measurement"])
    series = ",".join([measurement, *tags])
    field = escape_tag(row["field"])
    value = _field_literal(row["value_type"], row["value_text"])
    _observed_at, timestamp_ns = parse_rfc3339_ns(row["timestamp"])
    return f"{series} {field}={value} {timestamp_ns}"


def _flux_query(start: datetime, stop: datetime, bucket: str) -> str:
    """Build the Flux query that projects one window into typed replay rows.

    Every tag is projected with an empty-string default, so a row missing a tag still
    decodes rather than dropping out of the replay.

    Args:
        start: Inclusive window start.
        stop: Exclusive window end.
        bucket: Source bucket.

    Returns:
        The Flux query text.
    """

    start_text = format_aware_rfc3339(start)
    stop_text = format_aware_rfc3339(stop)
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


def _write_batch(settings: _ReplaySettings, lines: list[str]) -> int:
    """Write one replay batch and return the accepted status."""

    return write_bucket_lines(
        settings.influx_url,
        token=settings.token,
        org=settings.org,
        bucket=settings.bucket,
        payload=("\n".join(lines) + "\n").encode(),
        timeout=120,
        description="Influx replay write",
    )


@dataclass(frozen=True)
class _ReplaySettings:
    """Destination, window, and batching policy for one replay run.

    Attributes:
        influx_url: InfluxDB base URL for both the read and the write.
        token: Token authorized for both the read and the write.
        org: InfluxDB organization.
        bucket: Source and destination bucket.
        start: Inclusive window start.
        end: Exclusive window end.
        batch_lines: Maximum line-protocol lines per write request.
        apply: Whether to write. A dry run projects and counts without writing.
    """

    influx_url: str
    token: str
    org: str
    bucket: str
    start: datetime
    end: datetime
    batch_lines: int
    apply: bool


@dataclass
class _LineBatch:
    """Buffer replay lines and write them once the batch is full.

    Attributes:
        settings: Destination and batching policy for the run.
        lines: Lines awaiting a write.
        statuses: Accepted write statuses, counted per response.
    """

    settings: _ReplaySettings
    lines: list[str] = field(default_factory=list)
    statuses: Counter[int] = field(default_factory=Counter)

    def add(self, line: str) -> None:
        """Buffer one rendered line and write the batch when it is full.

        A dry run never writes, so it does not buffer either. Holding every line
        would grow with the replay window and never be read.
        """

        if not self.settings.apply:
            return
        self.lines.append(line)
        if len(self.lines) >= self.settings.batch_lines:
            self.flush()

    def flush(self) -> None:
        """Write any buffered lines and count the accepted status."""

        if not self.lines:
            return
        self.statuses[_write_batch(self.settings, self.lines)] += 1
        self.lines = []


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the replay command's window, destination, and batching options."""

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--influx-url",
        default=(
            "http://nrp-thingsboard-influxdb-influxdb2.nrp-thingsboard.svc.cluster.local"
        ),
    )
    parser.add_argument("--influx-token-env", default="INFLUXDB_TOKEN")
    parser.add_argument("--org", default=DEFAULT_ORG)
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--batch-lines", type=int, default=5_000)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path, required=True)
    return parser.parse_args(argv)


def _replay_settings(args: argparse.Namespace) -> _ReplaySettings:
    """Resolve the write token and reject an unusable batch size or window.

    Args:
        args: Parsed command arguments.

    Returns:
        The validated settings for one replay run.

    Raises:
        ValueError: If the token is absent, the batch size is below one, or the
            window does not end after it starts.
    """

    token = required_raw_env(args.influx_token_env)
    if args.batch_lines < 1:
        raise ValueError("batch-lines must be positive")
    start = parse_aware_rfc3339_utc(args.start)
    end = parse_aware_rfc3339_utc(args.end)
    if end <= start:
        raise ValueError("end must be after start")
    return _ReplaySettings(
        influx_url=args.influx_url,
        token=token,
        org=args.org,
        bucket=args.bucket,
        start=start,
        end=end,
        batch_lines=args.batch_lines,
        apply=args.apply,
    )


def _day_windows(start: datetime, end: datetime) -> Iterator[tuple[datetime, datetime]]:
    """Yield successive one-day windows covering the range, last one short.

    Reading one day at a time bounds the memory each Flux response needs, which
    lets one command replay a window of any length.
    """

    cursor = start
    while cursor < end:
        stop = min(cursor + timedelta(days=1), end)
        yield cursor, stop
        cursor = stop


def _count_row(counts: Counter[str], row: Mapping[str, str]) -> None:
    """Count one replayed row by total, measurement, and value type."""

    counts["point_count"] += 1
    counts[f"measurement:{row['measurement']}"] += 1
    counts[f"type:{row['value_type']}"] += 1


def _replay_window(settings: _ReplaySettings) -> tuple[Counter[str], Counter[int]]:
    """Project every row in the window, writing batches when applying.

    Every row is rendered even during a dry run, so an unsupported field type or a
    non-finite float fails the projection before any write is attempted.

    Args:
        settings: Destination, window, and batching policy for the run.

    Returns:
        Row counts keyed by total, measurement, and value type, and the accepted
        write statuses counted per response.

    Raises:
        ValueError: If a row cannot be rendered or InfluxDB rejects a write.
    """

    counts: Counter[str] = Counter()
    batch = _LineBatch(settings)
    for window_start, window_stop in _day_windows(settings.start, settings.end):
        before = counts["point_count"]
        print(
            f"replaying {window_start.isoformat()} through {window_stop.isoformat()}",
            flush=True,
        )
        for row in stream_flux_csv_rows(
            settings.influx_url,
            settings.token,
            settings.org,
            _flux_query(window_start, window_stop, settings.bucket),
            timeout=600,
        ):
            batch.add(line_protocol(row))
            _count_row(counts, row)
        print(
            f"projected {counts['point_count'] - before} points for this window",
            flush=True,
        )
    batch.flush()
    return counts, batch.statuses


def _counts_by_prefix(counts: Counter[str], prefix: str) -> dict[str, int]:
    """Project the counts under one prefix into a plain mapping in key order."""

    return {
        key.removeprefix(prefix): value
        for key, value in sorted(counts.items())
        if key.startswith(prefix)
    }


def _replay_report(
    settings: _ReplaySettings,
    counts: Counter[str],
    statuses: Counter[int],
) -> dict[str, Any]:
    """Build the credential-free replay report for the completed window."""

    return {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "apply": settings.apply,
        "window_start": format_aware_rfc3339(settings.start),
        "window_end": format_aware_rfc3339(settings.end),
        "point_count": counts["point_count"],
        "measurements": _counts_by_prefix(counts, "measurement:"),
        "value_types": _counts_by_prefix(counts, "type:"),
        "write_http_statuses": {
            str(status): value for status, value in sorted(statuses.items())
        },
        "token_in_report": False,
    }


def main() -> int:
    """Replay one primary device window and write its report."""

    require_incluster_runtime("Influx primary-device replay")
    args = _parse_args()
    try:
        settings = _replay_settings(args)
        counts, statuses = _replay_window(settings)
        emit_json_report(_replay_report(settings, counts, statuses), output_path=args.report)
        return 0
    except (HTTPError, URLError, OSError, ValueError) as error:
        print(f"Influx device-window replay failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
