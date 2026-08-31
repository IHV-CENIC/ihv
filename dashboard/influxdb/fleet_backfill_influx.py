"""Read and write InfluxDB state for timestamp-safe fleet backfills."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
import json
from urllib.parse import urlencode

from dashboard.influxdb.fleet_backfill_planning import PlannedPoint
from dashboard.influxdb.fleet_backfill_serialization import line_protocol
from dashboard.influxdb.query_transport import stream_flux_csv_rows
from dashboard.influxdb.write_transport import post_line_protocol
from scripts.time_helpers import format_unix_timestamp_ms


DEFAULT_BUCKET = "ihv"
DEFAULT_ORG = "Iron Horse Vineyards"


def frame_times(
    base_url: str,
    token: str,
    org: str,
    bucket: str,
    start_ms: int,
    end_ms: int,
    *,
    device_name: str | None = None,
) -> dict[tuple[str, int], list[int]]:
    """Return canonical Influx event timestamps keyed by device and frame counter.

    Args:
        base_url: InfluxDB API base URL.
        token: Operator token authorized to query the selected bucket.
        org: InfluxDB organization name.
        bucket: Bucket containing canonical ChirpStack device measurements.
        start_ms: Inclusive Unix-millisecond lower bound.
        end_ms: Inclusive Unix-millisecond upper bound.
        device_name: Optional exact device-name constraint.

    Returns:
        Nanosecond event timestamps grouped by device and integer frame counter.
    """

    device_filter = f" and r.device_name == {json.dumps(device_name)}" if device_name else ""
    frame_filter = 'r._measurement == "device_uplink" and r._field == "f_cnt"' + device_filter
    frame_projection = (
        "{device_name: r.device_name, event_ns: int(v: r._time), "
        "frame_counter: string(v: r._value)}"
    )
    start = format_unix_timestamp_ms(start_ms)
    stop = format_unix_timestamp_ms(end_ms + 1)
    query = f"""
from(bucket: {json.dumps(bucket)})
  |> range(start: {start}, stop: {stop})
  |> filter(fn: (r) => {frame_filter})
  |> map(fn: (r) => ({frame_projection}))
  |> group()
""".strip()
    result: dict[tuple[str, int], list[int]] = defaultdict(list)
    for row in stream_flux_csv_rows(base_url, token, org, query, timeout=180):
        try:
            key = (row["device_name"], int(float(row["frame_counter"])))
            result[key].append(int(row["event_ns"]))
        except (KeyError, TypeError, ValueError):
            continue
    return dict(result)


def payload_presence(
    base_url: str,
    token: str,
    org: str,
    bucket: str,
    start_ms: int,
    end_ms: int,
    *,
    device_name: str | None = None,
) -> set[tuple[str, str, int]]:
    """Return existing payload identities without retaining field values.

    Args:
        base_url: InfluxDB API base URL.
        token: Operator token authorized to query the selected bucket.
        org: InfluxDB organization name.
        bucket: Bucket containing canonical ChirpStack device measurements.
        start_ms: Inclusive Unix-millisecond lower bound.
        end_ms: Inclusive Unix-millisecond upper bound.
        device_name: Optional exact device-name constraint.

    Returns:
        Existing device, payload measurement, and nanosecond timestamp identities.
    """

    device_filter = f" and r.device_name == {json.dumps(device_name)}" if device_name else ""
    payload_filter = (
        '(strings.hasPrefix(v: r._measurement, prefix: "device_frmpayload_data_") or '
        '(r._measurement == "device_uplink" and r._field == "f_cnt"))' + device_filter
    )
    payload_projection = (
        "{device_name: r.device_name, measurement: r._measurement, event_ns: int(v: r._time)}"
    )
    start = format_unix_timestamp_ms(start_ms)
    stop = format_unix_timestamp_ms(end_ms + 1)
    query = f"""
import "strings"

from(bucket: {json.dumps(bucket)})
  |> range(start: {start}, stop: {stop})
  |> filter(fn: (r) => {payload_filter})
  |> map(fn: (r) => ({payload_projection}))
  |> group()
""".strip()
    result: set[tuple[str, str, int]] = set()
    for row in stream_flux_csv_rows(base_url, token, org, query, timeout=180):
        try:
            result.add((row["device_name"], row["measurement"], int(row["event_ns"])))
        except (KeyError, TypeError, ValueError):
            continue
    return result


def write_points(
    base_url: str,
    token: str,
    org: str,
    bucket: str,
    points: Sequence[PlannedPoint],
    batch_lines: int,
    *,
    group_by_day: bool = True,
) -> list[int]:
    """Write bounded point batches using canonical field types.

    Points are grouped by measurement and UTC day before batching so one type failure remains
    isolated to a narrow recovery surface.

    Args:
        base_url: InfluxDB API base URL.
        token: Operator token authorized to write the selected bucket.
        org: InfluxDB organization name.
        bucket: Destination bucket.
        points: Planned typed points to write.
        batch_lines: Maximum lines in one request.
        group_by_day: Whether to isolate each measurement's writes by UTC day. Broad,
            already-validated parity repairs may disable this to avoid thousands of tiny
            requests while remaining bounded by measurement and batch size.

    Returns:
        HTTP status for every successful write batch.

    Raises:
        ValueError: If the batch size is invalid or InfluxDB rejects a write.
    """

    if batch_lines < 1:
        raise ValueError("batch-lines must be positive")
    query = urlencode({"org": org, "bucket": bucket, "precision": "ns"})
    endpoint = f"{base_url.rstrip('/')}/api/v2/write?{query}"
    statuses: list[int] = []

    day_ns = 24 * 60 * 60 * 1_000_000_000
    groups: dict[tuple[str, int], list[PlannedPoint]] = defaultdict(list)
    for point in points:
        day_group = point.timestamp_ns // day_ns if group_by_day else 0
        groups[(point.measurement, day_group)].append(point)

    for group_key in sorted(groups):
        group = groups[group_key]
        for offset in range(0, len(group), batch_lines):
            body = (
                "\n".join(
                    line_protocol(point) for point in group[offset : offset + batch_lines]
                )
                + "\n"
            ).encode("utf-8")
            response = post_line_protocol(
                endpoint,
                token=token,
                payload=body,
                timeout=60,
            )
            statuses.append(response.status)
            if response.status != 204:
                message = response.body.decode("utf-8", errors="replace")[:500]
                raise ValueError(f"InfluxDB write returned HTTP {response.status}: {message}")
    return statuses


def merge_frame_times(
    destination: dict[tuple[str, int], list[int]],
    source: Mapping[tuple[str, int], Sequence[int]],
) -> None:
    """Merge frame indexes without discarding counter-reset candidates.

    Args:
        destination: Mutable aggregate frame index.
        source: Additional frame timestamps keyed by device and counter.
    """

    for key, values in source.items():
        destination.setdefault(key, []).extend(values)
