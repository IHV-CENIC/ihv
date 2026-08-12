#!/usr/bin/env python3
"""Materialize and rebuild Dragino numeric Influx measurements from ThingsBoard."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import concurrent.futures
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import heapq
import json
import math
import os
from pathlib import Path
import shutil
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import grpc
import psycopg2

from dashboard.chirpstack.client import load_settings
from dashboard.influxdb.fleet_backfill_influx import (
    DEFAULT_BUCKET,
    DEFAULT_ORG,
    frame_times,
    merge_frame_times,
)
from dashboard.influxdb.fleet_backfill_planning import (
    ChirpStackTarget,
    SourcePacket,
    SourceValue,
    flux_timestamp,
    integer_value,
    nearest_frame_timestamp,
    parse_timestamp,
    port_value,
    source_value_from_columns,
)
from dashboard.influxdb.fleet_backfill_sources import (
    discover_chirpstack_targets,
    match_sources,
    read_thingsboard_devices,
)
from dashboard.influxdb.line_protocol import escape_measurement, render_tags
from scripts.json_helpers import write_json


HISTORY_START = "2025-10-23T00:00:00Z"
NUMERIC_KEYS = frozenset(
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


def _numeric_value(source: SourceValue) -> float:
    """Return a finite float only from ThingsBoard numeric storage columns."""

    if source.kind not in {"float", "integer"}:
        raise ValueError(
            f"numeric schema source used ThingsBoard {source.kind} storage: {source.value!r}"
        )
    value = float(source.value)
    if not math.isfinite(value):
        raise ValueError(f"non-finite numeric schema source: {source.value!r}")
    return value


def _numeric_line(
    target: ChirpStackTarget,
    *,
    source_key: str,
    source_value: SourceValue,
    f_port: str,
    timestamp_ns: int,
) -> str:
    """Build one float-valued canonical ChirpStack payload line."""

    measurement = escape_measurement(f"device_frmpayload_{source_key}")
    tags = {
        "application_name": target.application_name,
        "dev_eui": target.dev_eui,
        "device_name": target.device_name,
        "f_port": f_port,
    }
    rendered_tags = render_tags(tags)
    return (
        f"{measurement},{rendered_tags} value={repr(_numeric_value(source_value))} "
        f"{timestamp_ns}"
    )


def _source_key_ids(connection: Any) -> dict[int, str]:
    """Resolve only numeric payload keys plus packet-correlation keys."""

    requested = sorted(NUMERIC_KEYS | {"f_cnt", "f_port"})
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT key_id, key FROM key_dictionary WHERE key = ANY(%s)",
            (requested,),
        )
        return dict(cursor.fetchall())


def _stream_rows(
    connection: Any,
    *,
    device_id: str,
    key_ids: dict[int, str],
    start_ms: int,
    end_ms: int,
) -> Any:
    """Yield source rows with a server-side cursor instead of loading history in memory."""

    cursors = []
    try:
        streams = []
        for key_id, key in sorted(key_ids.items()):
            cursor = connection.cursor(name=f"numeric_{device_id.replace('-', '')}_{key_id}")
            cursor.itersize = 20_000
            cursor.execute(
                """
                SELECT %s, t.ts, t.dbl_v, t.long_v, t.str_v, t.bool_v
                FROM ts_kv t
                WHERE t.entity_id = %s AND t.key = %s
                  AND t.ts >= %s AND t.ts <= %s
                ORDER BY t.ts
                """,
                (key, device_id, key_id, start_ms, end_ms),
            )
            cursors.append(cursor)
            streams.append(iter(cursor))
        yield from heapq.merge(*streams, key=lambda row: (row[1], row[0]))
    finally:
        for cursor in cursors:
            cursor.close()


def _flush_packet(
    output: Any,
    *,
    target: ChirpStackTarget,
    timestamp_ms: int,
    values: dict[str, SourceValue],
    frames: dict[tuple[str, int], list[int]],
    counts: Counter[str],
) -> None:
    """Validate and write one timestamp-grouped numeric payload packet."""

    fields = {key: value for key, value in values.items() if key in NUMERIC_KEYS}
    if not fields:
        return
    if "f_cnt" not in values or "f_port" not in values:
        raise ValueError(
            f"{target.device_name} numeric payload at {timestamp_ms} lacks f_cnt or f_port"
        )
    packet = SourcePacket(
        target=target,
        timestamp_ms=timestamp_ms,
        frame_counter=integer_value(values["f_cnt"]),
        f_port=port_value(values["f_port"]),
        fields=fields,
    )
    timestamp_ns = nearest_frame_timestamp(packet, frames)
    if timestamp_ns is None:
        timestamp_ns = timestamp_ms * 1_000_000
        counts["thingsboard_timestamp_points"] += len(fields)
    else:
        counts["canonical_influx_timestamp_points"] += len(fields)
    for source_key, source_value in fields.items():
        output.write(
            (
                _numeric_line(
                    target,
                    source_key=source_key,
                    source_value=source_value,
                    f_port=packet.f_port,
                    timestamp_ns=timestamp_ns,
                )
                + "\n"
            ).encode()
        )
        counts[f"measurement:device_frmpayload_{source_key}"] += 1
        counts[f"device:{target.device_name}"] += 1
        counts["line_count"] += 1


def _materialize(args: argparse.Namespace, token: str, tb_password: str) -> dict[str, Any]:
    """Build a complete compressed recovery stream before destructive work."""

    start_ms = parse_timestamp(args.start)
    end_ms = parse_timestamp(args.end)
    connection = psycopg2.connect(
        host=args.tb_host,
        port=args.tb_port,
        dbname=args.tb_db,
        user=args.tb_user,
        password=tb_password,
        connect_timeout=20,
    )
    targets = [
        target
        for target in discover_chirpstack_targets(load_settings(args.chirpstack_env))
        if target.device_name.startswith(("SE01-LS-", "SE0X-LS-"))
    ]
    matches, missing = match_sources(targets, read_thingsboard_devices(connection))
    if missing or len(matches) != 8:
        raise ValueError(f"expected 8 mapped Dragino sources; missing={missing}")
    source_keys = _source_key_ids(connection)
    frames: dict[tuple[str, int], list[int]] = {}
    for target in targets:
        merge_frame_times(
            frames,
            frame_times(
                args.influx_url,
                token,
                args.org,
                args.bucket,
                start_ms,
                end_ms,
                device_name=target.device_name,
            ),
        )

    connection.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp_paths: dict[str, Path] = {}

    def materialize_target(target: ChirpStackTarget) -> tuple[Path, Counter[str]]:
        worker_connection = psycopg2.connect(
            host=args.tb_host,
            port=args.tb_port,
            dbname=args.tb_db,
            user=args.tb_user,
            password=tb_password,
            connect_timeout=20,
        )
        worker_counts: Counter[str] = Counter()
        temp_path = args.output.with_name(f"{args.output.name}.{target.device_name}.part.gz")
        with gzip.open(temp_path, "wb", compresslevel=6) as output:
            current_ts: int | None = None
            values: dict[str, SourceValue] = {}
            for key, timestamp_ms, dbl_v, long_v, str_v, bool_v in _stream_rows(
                worker_connection,
                device_id=matches[target],
                key_ids=source_keys,
                start_ms=start_ms,
                end_ms=end_ms,
            ):
                if current_ts is not None and timestamp_ms != current_ts:
                    _flush_packet(
                        output,
                        target=target,
                        timestamp_ms=current_ts,
                        values=values,
                        frames=frames,
                        counts=worker_counts,
                    )
                    values = {}
                current_ts = timestamp_ms
                source = source_value_from_columns((dbl_v, long_v, str_v, bool_v))
                if source is None:
                    raise ValueError(f"malformed ThingsBoard {key} at {timestamp_ms}")
                values[key] = source
            if current_ts is not None:
                _flush_packet(
                    output,
                    target=target,
                    timestamp_ms=current_ts,
                    values=values,
                    frames=frames,
                    counts=worker_counts,
                )
        worker_connection.close()
        return temp_path, worker_counts

    counts: Counter[str] = Counter()
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(targets)) as executor:
            futures = {
                executor.submit(materialize_target, target): target for target in targets
            }
            for future in concurrent.futures.as_completed(futures):
                target = futures[future]
                temp_path, worker_counts = future.result()
                temp_paths[target.device_name] = temp_path
                counts.update(worker_counts)
        with args.output.open("wb") as output:
            for target in targets:
                with temp_paths[target.device_name].open("rb") as source:
                    shutil.copyfileobj(source, output)
    finally:
        for temp_path in temp_paths.values():
            temp_path.unlink(missing_ok=True)

    digest = hashlib.sha256(args.output.read_bytes()).hexdigest()
    measurements = {
        key.removeprefix("measurement:"): value
        for key, value in sorted(counts.items())
        if key.startswith("measurement:")
    }
    if not measurements or counts["line_count"] != sum(measurements.values()):
        raise ValueError("numeric history materialization count invariant failed")
    return {
        "schema_version": 1,
        "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "apply": False,
        "type_contract": {
            "ThingsBoard": "dbl_v or long_v only",
            "ChirpStack": "JavaScript number",
            "InfluxDB": "float",
        },
        "window_start": flux_timestamp(start_ms),
        "window_end": flux_timestamp(end_ms),
        "device_count": len(targets),
        "line_count": counts["line_count"],
        "canonical_influx_timestamp_points": counts["canonical_influx_timestamp_points"],
        "thingsboard_timestamp_points": counts["thingsboard_timestamp_points"],
        "measurements": measurements,
        "devices": {
            key.removeprefix("device:"): value
            for key, value in sorted(counts.items())
            if key.startswith("device:")
        },
        "artifact": str(args.output),
        "artifact_sha256": digest,
        "backup_job": "influxdb-backup-manual-163550",
        "token_in_report": False,
    }


def _post(
    base_url: str,
    token: str,
    path: str,
    body: bytes,
    content_type: str,
    timeout: int,
) -> tuple[int, bytes]:
    """Issue one authenticated mutation and retain an error body for diagnosis."""

    request = Request(
        f"{base_url.rstrip('/')}{path}",
        data=body,
        headers={
            "Authorization": f"Token {token}",
            "Content-Type": content_type,
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, error.read()


def _write_artifact(
    args: argparse.Namespace, token: str, *, base_url: str
) -> tuple[int, Counter[int]]:
    """Stream the verified artifact to one Influx write endpoint."""

    write_query = urlencode({"org": args.org, "bucket": args.bucket, "precision": "ns"})
    write_statuses: Counter[int] = Counter()
    written = 0
    batch: list[bytes] = []
    with gzip.open(args.output, "rb") as source:
        for line in source:
            batch.append(line)
            if len(batch) < args.batch_lines:
                continue
            status, response_body = _post(
                base_url,
                token,
                f"/api/v2/write?{write_query}",
                b"".join(batch),
                "text/plain; charset=utf-8",
                120,
            )
            if status != 204:
                message = response_body.decode(errors="replace")[:500]
                raise ValueError(f"numeric rebuild write returned {status}: {message}")
            write_statuses[status] += 1
            written += len(batch)
            batch = []
        if batch:
            status, response_body = _post(
                base_url,
                token,
                f"/api/v2/write?{write_query}",
                b"".join(batch),
                "text/plain; charset=utf-8",
                120,
            )
            if status != 204:
                message = response_body.decode(errors="replace")[:500]
                raise ValueError(f"numeric rebuild write returned {status}: {message}")
            write_statuses[status] += 1
            written += len(batch)
    return written, write_statuses


def _apply(args: argparse.Namespace, token: str) -> dict[str, Any]:
    """Delete exact affected measurements from both replicas and load numeric history."""

    report = json.loads(args.report.read_text(encoding="utf-8"))
    if report.get("apply") is not False:
        raise ValueError("rebuild report is not an unapplied materialization")
    if hashlib.sha256(args.output.read_bytes()).hexdigest() != report.get("artifact_sha256"):
        raise ValueError("numeric rebuild artifact hash mismatch")
    measurements = report.get("measurements")
    if not isinstance(measurements, dict) or not measurements:
        raise ValueError("numeric rebuild report has no measurements")
    delete_query = urlencode({"org": args.org, "bucket": args.bucket})
    delete_statuses: dict[str, dict[str, int]] = defaultdict(dict)
    stop = (
        (
            datetime.fromisoformat(str(report["window_end"]).replace("Z", "+00:00"))
            + timedelta(milliseconds=1)
        )
        .isoformat()
        .replace("+00:00", "Z")
    )
    for measurement in sorted(measurements):
        body = json.dumps(
            {
                "start": report["window_start"],
                "stop": stop,
                "predicate": f'_measurement="{measurement}"',
            }
        ).encode()
        for label, base_url in (
            ("primary", args.influx_url),
            ("standby", args.standby_url),
        ):
            print(f"deleting {measurement} from {label}", flush=True)
            status, response_body = _post(
                base_url,
                token,
                f"/api/v2/delete?{delete_query}",
                body,
                "application/json",
                args.delete_timeout,
            )
            if status != 204:
                message = response_body.decode(errors="replace")[:500]
                raise ValueError(f"{label} delete {measurement} returned {status}: {message}")
            delete_statuses[measurement][label] = status
            print(f"deleted {measurement} from {label}: HTTP {status}", flush=True)

    written, write_statuses = _write_artifact(args, token, base_url=args.influx_url)
    if written != report["line_count"]:
        raise ValueError(f"wrote {written} lines, expected {report['line_count']}")
    report.update(
        {
            "apply": True,
            "applied_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "delete_statuses": delete_statuses,
            "written_line_count": written,
            "write_http_statuses": {
                str(status): count for status, count in sorted(write_statuses.items())
            },
        }
    )
    return report


def _replay(args: argparse.Namespace, token: str) -> dict[str, Any]:
    """Replay an applied artifact to primary after repairing direct replication."""

    report = json.loads(args.report.read_text(encoding="utf-8"))
    if report.get("apply") is not True:
        raise ValueError("rebuild report is not an applied materialization")
    if hashlib.sha256(args.output.read_bytes()).hexdigest() != report.get("artifact_sha256"):
        raise ValueError("numeric rebuild artifact hash mismatch")
    written, statuses = _write_artifact(args, token, base_url=args.influx_url)
    if written != report["line_count"]:
        raise ValueError(f"replayed {written} lines, expected {report['line_count']}")
    report["direct_replication_replay"] = {
        "replayed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "written_line_count": written,
        "write_http_statuses": {
            str(status): count for status, count in sorted(statuses.items())
        },
    }
    return report


def main() -> int:
    """Materialize by default or explicitly apply a verified numeric rebuild artifact."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--chirpstack-env", type=Path, default=Path(".env"))
    parser.add_argument("--influx-url", default="http://127.0.0.1:18086")
    parser.add_argument("--standby-url", default="http://127.0.0.1:18087")
    parser.add_argument("--influx-token-env", default="INFLUXDB_TOKEN")
    parser.add_argument("--org", default=DEFAULT_ORG)
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--tb-host", default="::1")
    parser.add_argument("--tb-port", type=int, default=15432)
    parser.add_argument("--tb-db", default="thingsboard")
    parser.add_argument("--tb-user", default="postgres")
    parser.add_argument("--tb-password-env", default="TB_PG_PASSWORD")
    parser.add_argument("--start", default=HISTORY_START)
    parser.add_argument("--end", required=True)
    parser.add_argument("--batch-lines", type=int, default=10_000)
    parser.add_argument("--delete-timeout", type=int, default=1_800)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    try:
        token = os.getenv(args.influx_token_env, "")
        tb_password = os.getenv(args.tb_password_env, "")
        if not token:
            raise ValueError(f"{args.influx_token_env} is required")
        if args.apply:
            result = _apply(args, token)
        elif args.replay:
            result = _replay(args, token)
        else:
            if not tb_password:
                raise ValueError(f"{args.tb_password_env} is required")
            result = _materialize(args, token, tb_password)
        write_json(args.report, result, create_parents=True, sort_keys=True)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (grpc.RpcError, HTTPError, URLError, OSError, ValueError) as error:
        print(f"Dragino numeric history rebuild failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
