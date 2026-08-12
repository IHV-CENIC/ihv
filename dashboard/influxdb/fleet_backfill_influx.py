"""Read and write InfluxDB state for timestamp-safe fleet backfills."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
import csv
import io
import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from dashboard.influxdb.fleet_backfill_planning import (
    PlannedPoint,
    flux_timestamp,
    line_protocol,
)


DEFAULT_BUCKET = "ihv"
DEFAULT_ORG = "Iron Horse Vineyards"


def _query_rows(base_url: str, token: str, org: str, query: str) -> list[dict[str, str]]:
    """Execute Flux and return one unannotated CSV table.

    Args:
        base_url: InfluxDB API base URL.
        token: Operator token authorized to query the selected bucket.
        org: InfluxDB organization name.
        query: Flux source text.

    Returns:
        CSV rows keyed by projected column name.
    """

    body = json.dumps(
        {
            "query": query,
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
    with urlopen(request, timeout=180) as response:
        payload = response.read().decode("utf-8")
    if not payload.strip():
        return []
    return list(csv.DictReader(io.StringIO(payload)))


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
    query = f"""
from(bucket: {json.dumps(bucket)})
  |> range(start: {flux_timestamp(start_ms)}, stop: {flux_timestamp(end_ms + 1)})
  |> filter(fn: (r) => {frame_filter})
  |> map(fn: (r) => ({frame_projection}))
  |> group()
""".strip()
    result: dict[tuple[str, int], list[int]] = defaultdict(list)
    for row in _query_rows(base_url, token, org, query):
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
        'strings.hasPrefix(v: r._measurement, prefix: "device_frmpayload_data_")'
        + device_filter
    )
    payload_projection = (
        "{device_name: r.device_name, measurement: r._measurement, event_ns: int(v: r._time)}"
    )
    query = f"""
import "strings"

from(bucket: {json.dumps(bucket)})
  |> range(start: {flux_timestamp(start_ms)}, stop: {flux_timestamp(end_ms + 1)})
  |> filter(fn: (r) => {payload_filter})
  |> map(fn: (r) => ({payload_projection}))
  |> group()
""".strip()
    result: set[tuple[str, str, int]] = set()
    for row in _query_rows(base_url, token, org, query):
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

    def post(body: bytes) -> tuple[int, bytes]:
        request = Request(
            endpoint,
            data=body,
            headers={
                "Authorization": f"Token {token}",
                "Content-Type": "text/plain; charset=utf-8",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=60) as response:
                return response.status, response.read()
        except HTTPError as error:
            return error.code, error.read()

    day_ns = 24 * 60 * 60 * 1_000_000_000
    groups: dict[tuple[str, int], list[PlannedPoint]] = defaultdict(list)
    for point in points:
        groups[(point.measurement, point.timestamp_ns // day_ns)].append(point)

    for group_key in sorted(groups):
        group = groups[group_key]
        for offset in range(0, len(group), batch_lines):
            body = (
                "\n".join(
                    line_protocol(point) for point in group[offset : offset + batch_lines]
                )
                + "\n"
            ).encode("utf-8")
            status, response_body = post(body)
            statuses.append(status)
            if status != 204:
                message = response_body.decode("utf-8", errors="replace")[:500]
                raise ValueError(f"InfluxDB write returned HTTP {status}: {message}")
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
