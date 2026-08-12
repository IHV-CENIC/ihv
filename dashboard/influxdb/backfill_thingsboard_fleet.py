#!/usr/bin/env python3
"""Backfill missing LoRaWAN payload fields from ThingsBoard into InfluxDB.

Packets are correlated by device and frame counter, not by sink timestamp.  When the
canonical Influx packet exists, a missing payload field is restored at that packet's exact
Influx timestamp.  When the whole Influx packet is absent, the retained ThingsBoard timestamp
is used unchanged.  This avoids applying a synthetic clock delta and avoids duplicating healthy
post-recovery packets whose two sink timestamps differ by a few milliseconds.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import io
import json
import math
import os
from pathlib import Path
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import grpc
import psycopg2
from chirpstack_api.api import application_pb2, application_pb2_grpc
from chirpstack_api.api import device_pb2, device_pb2_grpc

from dashboard.chirpstack.client import ChirpStackSettings, load_settings
from scripts.json_helpers import write_json


DEFAULT_START = "2026-07-31T16:08:00Z"
DEFAULT_BUCKET = "ihv"
DEFAULT_ORG = "Iron Horse Vineyards"
FULL_HISTORY_DEVICES = frozenset({"EM300-DI"})
FRAME_MATCH_TOLERANCE_MS = 5 * 60 * 1000
NUMERIC_CANONICAL_KEYS = frozenset(
    {
        "data_Soil_dielectric_constant",
        "data_Soil_dielectric_constant1",
        "data_Soil_dielectric_constant2",
        "data_Soil_dielectric_constant3",
        "data_Soil_dielectric_constant4",
        "data_s_flag",
        "data_temp_DS18B20",
        "data_temp_SOIL",
        "data_temp_SOIL1",
        "data_temp_SOIL2",
        "data_temp_SOIL3",
        "data_temp_SOIL4",
        "data_water_SOIL",
        "data_water_SOIL1",
        "data_water_SOIL2",
        "data_water_SOIL3",
        "data_water_SOIL4",
    }
)


@dataclass(frozen=True)
class ChirpStackTarget:
    """Identify one canonical ChirpStack device and its application."""

    application_name: str
    device_name: str
    dev_eui: str


@dataclass(frozen=True)
class SourceValue:
    """Preserve the typed ThingsBoard database value used for line protocol."""

    value: object
    kind: str


@dataclass(frozen=True)
class SourcePacket:
    """Hold all retained payload fields belonging to one ThingsBoard uplink."""

    target: ChirpStackTarget
    timestamp_ms: int
    frame_counter: int
    f_port: str
    fields: Mapping[str, SourceValue]


@dataclass(frozen=True)
class PlannedPoint:
    """Describe one missing Influx payload field ready for a bounded write."""

    target: ChirpStackTarget
    timestamp_ns: int
    f_port: str
    source_key: str
    source_value: SourceValue
    whole_packet_missing: bool

    @property
    def measurement(self) -> str:
        """Return the canonical ChirpStack Influx measurement name."""

        return f"device_frmpayload_{self.source_key}"


def _parse_timestamp(value: str) -> int:
    """Parse an RFC 3339 timestamp to Unix milliseconds."""

    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return int(parsed.timestamp() * 1000)


def _flux_timestamp(timestamp_ms: int) -> str:
    """Render Unix milliseconds as a Flux-compatible RFC 3339 timestamp."""

    return (
        datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _source_value(columns: Sequence[object]) -> SourceValue | None:
    """Return the single populated ThingsBoard value column with its storage type."""

    populated = [
        (kind, value)
        for kind, value in zip(("float", "integer", "string", "boolean"), columns)
        if value is not None
    ]
    if len(populated) != 1:
        return None
    kind, value = populated[0]
    return SourceValue(value=value, kind=kind)


def _integer(value: SourceValue) -> int:
    """Convert a ThingsBoard counter to an exact integer."""

    number = float(value.value)
    if not math.isfinite(number) or not number.is_integer():
        raise ValueError(f"expected integer telemetry, found {value.value!r}")
    return int(number)


def _port(value: SourceValue) -> str:
    """Render an FPort without a spurious decimal suffix."""

    if value.kind in {"float", "integer"}:
        return str(_integer(value))
    return str(value.value)


def build_packets(
    target: ChirpStackTarget,
    rows: Iterable[tuple[str, int, object, object, object, object]],
) -> tuple[list[SourcePacket], dict[str, int]]:
    """Group typed ThingsBoard rows into complete, counter-bearing payload packets."""

    grouped: dict[int, dict[str, SourceValue]] = defaultdict(dict)
    stats: dict[str, int] = defaultdict(int)
    for key, timestamp_ms, dbl_v, long_v, str_v, bool_v in rows:
        value = _source_value((dbl_v, long_v, str_v, bool_v))
        if value is None:
            stats["malformed_source_rows"] += 1
            continue
        if key in grouped[timestamp_ms]:
            raise ValueError(f"duplicate ThingsBoard key {key} at {timestamp_ms}")
        grouped[timestamp_ms][key] = value

    packets: list[SourcePacket] = []
    for timestamp_ms, values in sorted(grouped.items()):
        fields = {key: value for key, value in values.items() if key.startswith("data_")}
        if not fields:
            continue
        if "f_cnt" not in values:
            stats["payload_timestamps_without_frame_counter"] += 1
            continue
        if "f_port" not in values:
            stats["payload_timestamps_without_f_port"] += 1
            continue
        packets.append(
            SourcePacket(
                target=target,
                timestamp_ms=timestamp_ms,
                frame_counter=_integer(values["f_cnt"]),
                f_port=_port(values["f_port"]),
                fields=fields,
            )
        )
    stats["source_packets"] = len(packets)
    stats["source_payload_points"] = sum(len(packet.fields) for packet in packets)
    return packets, dict(stats)


def _nearest_frame_timestamp(
    packet: SourcePacket,
    frame_times: Mapping[tuple[str, int], Sequence[int]],
) -> int | None:
    """Return the nearest same-counter Influx event timestamp within the safe tolerance."""

    candidates = frame_times.get((packet.target.device_name, packet.frame_counter), ())
    if not candidates:
        return None
    nearest = min(candidates, key=lambda value: abs(value // 1_000_000 - packet.timestamp_ms))
    if abs(nearest // 1_000_000 - packet.timestamp_ms) > FRAME_MATCH_TOLERANCE_MS:
        return None
    return nearest


def plan_missing_points(
    packets: Iterable[SourcePacket],
    *,
    frame_times: Mapping[tuple[str, int], Sequence[int]],
    payload_presence: set[tuple[str, str, int]],
) -> tuple[list[PlannedPoint], dict[str, int]]:
    """Plan only absent payload fields, using canonical timestamps when available."""

    planned: list[PlannedPoint] = []
    stats: dict[str, int] = defaultdict(int)
    for packet in packets:
        canonical_ns = _nearest_frame_timestamp(packet, frame_times)
        whole_packet_missing = canonical_ns is None
        if whole_packet_missing:
            canonical_ns = packet.timestamp_ms * 1_000_000
            stats["missing_packets"] += 1
        else:
            stats["matched_packets"] += 1
        for source_key, source_value in packet.fields.items():
            measurement = f"device_frmpayload_{source_key}"
            identity = (packet.target.device_name, measurement, canonical_ns)
            if identity in payload_presence:
                stats["already_present_points"] += 1
                continue
            planned.append(
                PlannedPoint(
                    target=packet.target,
                    timestamp_ns=canonical_ns,
                    f_port=packet.f_port,
                    source_key=source_key,
                    source_value=source_value,
                    whole_packet_missing=whole_packet_missing,
                )
            )
            stats[
                "whole_packet_missing_points"
                if whole_packet_missing
                else "field_only_missing_points"
            ] += 1
    stats["planned_points"] = len(planned)
    return planned, dict(stats)


def _escape_measurement(value: str) -> str:
    """Escape an Influx line-protocol measurement."""

    return value.replace("\\", "\\\\").replace(",", "\\,").replace(" ", "\\ ")


def _escape_tag(value: str) -> str:
    """Escape an Influx line-protocol tag value."""

    return (
        value.replace("\\", "\\\\").replace(",", "\\,").replace("=", "\\=").replace(" ", "\\ ")
    )


def _field_value(source_key: str, source: SourceValue) -> str:
    """Render a typed ThingsBoard value using the primary Influx field contract."""

    if source_key in NUMERIC_CANONICAL_KEYS:
        if source.kind not in {"float", "integer"}:
            raise ValueError(
                f"canonical numeric field {source_key} used ThingsBoard "
                f"{source.kind} storage: {source.value!r}"
            )
        number = float(source.value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite sensor value: {source.value!r}")
        return repr(number)
    if source.kind == "string":
        value = str(source.value).replace("\r", "").replace("\n", "")
        return json.dumps(value, ensure_ascii=False)
    if source.kind == "boolean":
        return "true" if bool(source.value) else "false"
    number = float(source.value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite sensor value: {source.value!r}")
    return repr(number)


def line_protocol(point: PlannedPoint) -> str:
    """Build one canonical payload measurement line."""

    tags = {
        "application_name": point.target.application_name,
        "dev_eui": point.target.dev_eui,
        "device_name": point.target.device_name,
        "f_port": point.f_port,
    }
    rendered_tags = ",".join(
        f"{_escape_tag(key)}={_escape_tag(value)}" for key, value in tags.items()
    )
    return (
        f"{_escape_measurement(point.measurement)},{rendered_tags} "
        f"value={_field_value(point.source_key, point.source_value)} {point.timestamp_ns}"
    )


def _chirpstack_targets(settings: ChirpStackSettings) -> list[ChirpStackTarget]:
    """Discover every configured ChirpStack device and application."""

    channel = grpc.insecure_channel(settings.endpoint)
    applications = application_pb2_grpc.ApplicationServiceStub(channel)
    devices = device_pb2_grpc.DeviceServiceStub(channel)
    response = applications.List(
        application_pb2.ListApplicationsRequest(limit=100, tenant_id=settings.tenant_id),
        metadata=settings.metadata,
        timeout=20,
    )
    targets: list[ChirpStackTarget] = []
    for application in response.result:
        listed = devices.List(
            device_pb2.ListDevicesRequest(limit=100, application_id=application.id),
            metadata=settings.metadata,
            timeout=20,
        )
        targets.extend(
            ChirpStackTarget(application.name, item.name, item.dev_eui)
            for item in listed.result
        )
    return sorted(targets, key=lambda item: item.device_name)


def _thingsboard_devices(connection: Any) -> list[dict[str, str]]:
    """Read ThingsBoard device identities and retained ChirpStack attributes."""

    query = """
        SELECT d.id::text, d.name, kd.key,
               COALESCE(a.str_v, a.long_v::text, a.dbl_v::text, a.bool_v::text)
        FROM device d
        LEFT JOIN attribute_kv a ON a.entity_id = d.id
        LEFT JOIN key_dictionary kd
          ON kd.key_id = a.attribute_key
         AND kd.key IN ('application_name', 'device_name', 'dev_eui')
        ORDER BY d.name
    """
    records: dict[str, dict[str, str]] = {}
    with connection.cursor() as cursor:
        cursor.execute(query)
        for device_id, name, key, value in cursor:
            record = records.setdefault(device_id, {"id": device_id, "name": name})
            if key and value is not None:
                record[key] = str(value)
    return list(records.values())


def match_sources(
    targets: Sequence[ChirpStackTarget],
    thingsboard_devices: Sequence[Mapping[str, str]],
) -> tuple[dict[ChirpStackTarget, str], list[str]]:
    """Match ThingsBoard sources to canonical targets, preferring retained DevEUI."""

    by_eui = {
        item["dev_eui"].lower(): item for item in thingsboard_devices if item.get("dev_eui")
    }
    by_name = {item["name"]: item for item in thingsboard_devices}
    matches: dict[ChirpStackTarget, str] = {}
    missing: list[str] = []
    for target in targets:
        source = by_eui.get(target.dev_eui.lower()) or by_name.get(target.device_name)
        if source is None:
            source = by_name.get(target.application_name)
        if source is None:
            missing.append(target.device_name)
            continue
        matches[target] = source["id"]
    return matches, missing


def _telemetry_rows(
    connection: Any,
    *,
    device_id: str,
    key_ids: Sequence[int],
    start_ms: int,
    end_ms: int,
) -> list[tuple[str, int, object, object, object, object]]:
    """Read typed payload, frame-counter, and FPort rows for one source device."""

    query = """
        SELECT kd.key, t.ts, t.dbl_v, t.long_v, t.str_v, t.bool_v
        FROM ts_kv t
        JOIN key_dictionary kd ON kd.key_id = t.key
        WHERE t.entity_id = %s
          AND t.ts >= %s AND t.ts <= %s
          AND t.key = ANY(%s)
        ORDER BY t.ts, kd.key
    """
    with connection.cursor() as cursor:
        cursor.execute(query, (device_id, start_ms, end_ms, list(key_ids)))
        return list(cursor)


def _telemetry_key_ids(connection: Any) -> list[int]:
    """Resolve payload and correlation key IDs once for index-bounded source reads."""

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT key_id
            FROM key_dictionary
            WHERE key LIKE 'data_%%' OR key IN ('f_cnt', 'f_port')
            """
        )
        return [row[0] for row in cursor]


def _flux_query(base_url: str, token: str, org: str, query: str) -> list[dict[str, str]]:
    """Execute Flux and return a single unannotated CSV table."""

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


def _influx_frames(
    base_url: str,
    token: str,
    org: str,
    bucket: str,
    start_ms: int,
    end_ms: int,
    *,
    device_name: str | None = None,
) -> dict[tuple[str, int], list[int]]:
    """Return canonical Influx event timestamps keyed by device and frame counter."""

    device_filter = f" and r.device_name == {json.dumps(device_name)}" if device_name else ""
    frame_filter = 'r._measurement == "device_uplink" and r._field == "f_cnt"' + device_filter
    frame_projection = (
        "{device_name: r.device_name, event_ns: int(v: r._time), "
        "frame_counter: string(v: r._value)}"
    )
    query = f"""
from(bucket: {json.dumps(bucket)})
  |> range(start: {_flux_timestamp(start_ms)}, stop: {_flux_timestamp(end_ms + 1)})
  |> filter(fn: (r) => {frame_filter})
  |> map(fn: (r) => ({frame_projection}))
  |> group()
""".strip()
    result: dict[tuple[str, int], list[int]] = defaultdict(list)
    for row in _flux_query(base_url, token, org, query):
        try:
            key = (row["device_name"], int(float(row["frame_counter"])))
            result[key].append(int(row["event_ns"]))
        except (KeyError, TypeError, ValueError):
            continue
    return dict(result)


def _payload_presence(
    base_url: str,
    token: str,
    org: str,
    bucket: str,
    start_ms: int,
    end_ms: int,
    *,
    device_name: str | None = None,
) -> set[tuple[str, str, int]]:
    """Return existing payload identities without retaining field values."""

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
  |> range(start: {_flux_timestamp(start_ms)}, stop: {_flux_timestamp(end_ms + 1)})
  |> filter(fn: (r) => {payload_filter})
  |> map(fn: (r) => ({payload_projection}))
  |> group()
""".strip()
    result: set[tuple[str, str, int]] = set()
    for row in _flux_query(base_url, token, org, query):
        try:
            result.add((row["device_name"], row["measurement"], int(row["event_ns"])))
        except (KeyError, TypeError, ValueError):
            continue
    return result


def _write_points(
    base_url: str,
    token: str,
    org: str,
    bucket: str,
    points: Sequence[PlannedPoint],
    batch_lines: int,
) -> list[int]:
    """Write bounded batches using the canonical field types."""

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


def _merge_frame_times(
    destination: dict[tuple[str, int], list[int]],
    source: Mapping[tuple[str, int], Sequence[int]],
) -> None:
    """Merge frame indexes without discarding counter-reset candidates."""

    for key, values in source.items():
        destination.setdefault(key, []).extend(values)


def main() -> int:
    """Plan or apply the fleet-wide missing-payload backfill."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--chirpstack-env", type=Path, default=Path(".env"))
    parser.add_argument("--influx-url", default="http://127.0.0.1:18086")
    parser.add_argument("--influx-token-env", default="INFLUXDB_TOKEN")
    parser.add_argument("--org", default=DEFAULT_ORG)
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--tb-host", default="127.0.0.1")
    parser.add_argument("--tb-port", type=int, default=15432)
    parser.add_argument("--tb-db", default="thingsboard")
    parser.add_argument("--tb-user", default="postgres")
    parser.add_argument("--tb-password-env", default="TB_PG_PASSWORD")
    parser.add_argument("--start", default=DEFAULT_START)
    parser.add_argument(
        "--end",
        default=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    )
    parser.add_argument("--batch-lines", type=int, default=2_500)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument(
        "--replay-existing",
        action="store_true",
        help="rewrite all source points idempotently so direct replication can reseed standby",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path(
            "dashboard/chirpstack/reconciliation/thingsboard-fleet-influx-backfill.json"
        ),
    )
    args = parser.parse_args()

    try:
        token = os.getenv(args.influx_token_env, "")
        tb_password = os.getenv(args.tb_password_env, "")
        if not token:
            raise ValueError(f"{args.influx_token_env} is required")
        if not tb_password:
            raise ValueError(f"{args.tb_password_env} is required")
        start_ms = _parse_timestamp(args.start)
        end_ms = _parse_timestamp(args.end)
        if end_ms <= start_ms:
            raise ValueError("end must be after start")
        if args.replay_existing and not args.apply:
            raise ValueError("--replay-existing requires --apply")

        connection = psycopg2.connect(
            host=args.tb_host,
            port=args.tb_port,
            dbname=args.tb_db,
            user=args.tb_user,
            password=tb_password,
            connect_timeout=20,
        )
        targets = _chirpstack_targets(load_settings(args.chirpstack_env))
        source_matches, missing_sources = match_sources(
            targets, _thingsboard_devices(connection)
        )
        telemetry_key_ids = _telemetry_key_ids(connection)

        frames = _influx_frames(
            args.influx_url, token, args.org, args.bucket, start_ms, end_ms
        )
        presence = _payload_presence(
            args.influx_url, token, args.org, args.bucket, start_ms, end_ms
        )
        for device_name in FULL_HISTORY_DEVICES:
            _merge_frame_times(
                frames,
                _influx_frames(
                    args.influx_url,
                    token,
                    args.org,
                    args.bucket,
                    0,
                    end_ms,
                    device_name=device_name,
                ),
            )
            presence.update(
                _payload_presence(
                    args.influx_url,
                    token,
                    args.org,
                    args.bucket,
                    0,
                    end_ms,
                    device_name=device_name,
                )
            )

        all_points: list[PlannedPoint] = []
        device_reports: list[dict[str, Any]] = []
        for target, device_id in source_matches.items():
            source_start = 0 if target.device_name in FULL_HISTORY_DEVICES else start_ms
            packets, source_stats = build_packets(
                target,
                _telemetry_rows(
                    connection,
                    device_id=device_id,
                    key_ids=telemetry_key_ids,
                    start_ms=source_start,
                    end_ms=end_ms,
                ),
            )
            points, plan_stats = plan_missing_points(
                packets,
                frame_times=frames,
                payload_presence=set() if args.replay_existing else presence,
            )
            all_points.extend(points)
            device_reports.append(
                {
                    "application_name": target.application_name,
                    "device_name": target.device_name,
                    "dev_eui": target.dev_eui,
                    "source_start": _flux_timestamp(source_start),
                    "planned_measurements": dict(
                        sorted(Counter(point.measurement for point in points).items())
                    ),
                    **source_stats,
                    **plan_stats,
                }
            )
        connection.close()

        statuses: list[int] = []
        remaining_after_write: list[PlannedPoint] | None = [] if args.apply else None
        if args.apply and all_points:
            statuses = _write_points(
                args.influx_url,
                token,
                args.org,
                args.bucket,
                all_points,
                args.batch_lines,
            )
            post_write_presence = _payload_presence(
                args.influx_url,
                token,
                args.org,
                args.bucket,
                start_ms,
                end_ms,
            )
            for device_name in FULL_HISTORY_DEVICES:
                post_write_presence.update(
                    _payload_presence(
                        args.influx_url,
                        token,
                        args.org,
                        args.bucket,
                        0,
                        end_ms,
                        device_name=device_name,
                    )
                )
            remaining_after_write = [
                point
                for point in all_points
                if (
                    point.target.device_name,
                    point.measurement,
                    point.timestamp_ns,
                )
                not in post_write_presence
            ]
            if remaining_after_write:
                raise ValueError(
                    "post-write Influx identity audit still finds "
                    f"{len(remaining_after_write)} missing payload points"
                )
        report = {
            "schema_version": 1,
            "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "apply": args.apply,
            "replay_existing": args.replay_existing,
            "bucket": args.bucket,
            "window_start": _flux_timestamp(start_ms),
            "window_end": _flux_timestamp(end_ms),
            "timestamp_policy": (
                "Use exact Influx event timestamp for a matched frame counter; otherwise use "
                "the retained ThingsBoard timestamp unchanged."
            ),
            "target_count": len(targets),
            "matched_source_count": len(source_matches),
            "missing_thingsboard_sources": missing_sources,
            "full_history_devices": sorted(FULL_HISTORY_DEVICES),
            "planned_point_count": len(all_points),
            "planned_measurements": dict(
                sorted(Counter(point.measurement for point in all_points).items())
            ),
            "written_point_count": len(all_points) if args.apply else 0,
            "write_batch_count": len(statuses),
            "write_http_statuses": sorted(set(statuses)),
            "post_write_remaining_point_count": (
                len(remaining_after_write) if remaining_after_write is not None else None
            ),
            "devices": device_reports,
            "excluded": {
                "device_uplink": (
                    "ThingsBoard does not retain the canonical per-packet frequency tag."
                ),
                "device_status": "Not sensor payload data and does not share frame counters.",
            },
            "token_in_report": False,
        }
        write_json(args.report, report, create_parents=True, sort_keys=True)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    except (grpc.RpcError, HTTPError, URLError, OSError, ValueError) as error:
        print(f"Fleet InfluxDB backfill failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "ChirpStackTarget",
    "PlannedPoint",
    "SourcePacket",
    "SourceValue",
    "build_packets",
    "line_protocol",
    "match_sources",
    "plan_missing_points",
]
