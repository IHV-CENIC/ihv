"""Materialize typed Dragino history from ThingsBoard without mutating InfluxDB.

The materializer reads the exact eight SE01-LS/SE0X-LS sources, preserves safe existing Influx
event timestamps when frame counters correlate, and writes a hash-addressed gzip artifact for
later separately authorized mutation.
"""

from __future__ import annotations

from collections import Counter
import concurrent.futures
from dataclasses import dataclass
from datetime import datetime, timezone
import gzip
import hashlib
import heapq
import math
from pathlib import Path
import shutil
from typing import Any

import psycopg2

from dashboard.chirpstack.client import load_settings
from dashboard.influxdb.fleet_backfill_influx import frame_times, merge_frame_times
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


@dataclass(frozen=True)
class DraginoMaterializationSettings:
    """Configure read-only Dragino source discovery and artifact construction.

    Attributes:
        chirpstack_env: Environment file used for authenticated ChirpStack discovery.
        influx_url: Primary InfluxDB URL queried for canonical frame timestamps.
        org: InfluxDB organization name.
        bucket: InfluxDB bucket containing canonical frame counters.
        tb_host: ThingsBoard PostgreSQL host.
        tb_port: ThingsBoard PostgreSQL port.
        tb_db: ThingsBoard PostgreSQL database name.
        tb_user: ThingsBoard PostgreSQL user.
        start: Inclusive RFC 3339 materialization start.
        end: Inclusive RFC 3339 materialization end.
        output: Destination gzip line-protocol artifact.
    """

    chirpstack_env: Path
    influx_url: str
    org: str
    bucket: str
    tb_host: str
    tb_port: int
    tb_db: str
    tb_user: str
    start: str
    end: str
    output: Path


def numeric_value(source: SourceValue) -> float:
    """Return a finite float only from ThingsBoard numeric storage columns.

    Args:
        source: Typed ThingsBoard value from one numeric sensor field.

    Returns:
        Finite floating-point representation used by the canonical Influx schema.

    Raises:
        ValueError: If the source uses string/boolean storage or is non-finite.
    """

    if source.kind not in {"float", "integer"}:
        raise ValueError(
            f"numeric schema source used ThingsBoard {source.kind} storage: {source.value!r}"
        )
    value = float(source.value)
    if not math.isfinite(value):
        raise ValueError(f"non-finite numeric schema source: {source.value!r}")
    return value


def numeric_line(
    target: ChirpStackTarget,
    *,
    source_key: str,
    source_value: SourceValue,
    f_port: str,
    timestamp_ns: int,
) -> str:
    """Build one float-valued canonical ChirpStack payload line.

    Args:
        target: Canonical application/device identity used for tags.
        source_key: ThingsBoard numeric payload key.
        source_value: Typed ThingsBoard numeric value.
        f_port: Canonical string representation of the packet FPort.
        timestamp_ns: Selected event timestamp in Unix nanoseconds.

    Returns:
        Complete InfluxDB line-protocol row.

    Raises:
        ValueError: If the source value violates the numeric schema.
    """

    measurement = escape_measurement(f"device_frmpayload_{source_key}")
    tags = {
        "application_name": target.application_name,
        "dev_eui": target.dev_eui,
        "device_name": target.device_name,
        "f_port": f_port,
    }
    return (
        f"{measurement},{render_tags(tags)} value={repr(numeric_value(source_value))} "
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
    """Yield merged key streams through server-side cursors instead of loading all history."""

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
                numeric_line(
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


def materialize_numeric_history(
    settings: DraginoMaterializationSettings,
    token: str,
    tb_password: str,
) -> dict[str, Any]:
    """Build a complete compressed recovery stream before destructive work.

    Args:
        settings: Read-only source and output settings.
        token: InfluxDB query token used only for canonical timestamp lookup.
        tb_password: ThingsBoard PostgreSQL password.

    Returns:
        Unapplied materialization report including counts and the artifact SHA-256 digest.

    Raises:
        ValueError: If the window, eight-device mapping, source rows, or count invariant fails.
        OSError: If the artifact cannot be written or hashed.
    """

    start_ms = parse_timestamp(settings.start)
    end_ms = parse_timestamp(settings.end)
    connection = psycopg2.connect(
        host=settings.tb_host,
        port=settings.tb_port,
        dbname=settings.tb_db,
        user=settings.tb_user,
        password=tb_password,
        connect_timeout=20,
    )
    targets = [
        target
        for target in discover_chirpstack_targets(load_settings(settings.chirpstack_env))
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
                settings.influx_url,
                token,
                settings.org,
                settings.bucket,
                start_ms,
                end_ms,
                device_name=target.device_name,
            ),
        )

    connection.close()
    settings.output.parent.mkdir(parents=True, exist_ok=True)
    temp_paths: dict[str, Path] = {}

    def materialize_target(target: ChirpStackTarget) -> tuple[Path, Counter[str]]:
        worker_connection = psycopg2.connect(
            host=settings.tb_host,
            port=settings.tb_port,
            dbname=settings.tb_db,
            user=settings.tb_user,
            password=tb_password,
            connect_timeout=20,
        )
        worker_counts: Counter[str] = Counter()
        temp_path = settings.output.with_name(
            f"{settings.output.name}.{target.device_name}.part.gz"
        )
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
        with settings.output.open("wb") as output:
            for target in targets:
                with temp_paths[target.device_name].open("rb") as source:
                    shutil.copyfileobj(source, output)
    finally:
        for temp_path in temp_paths.values():
            temp_path.unlink(missing_ok=True)

    digest = hashlib.sha256(settings.output.read_bytes()).hexdigest()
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
        "artifact": str(settings.output),
        "artifact_sha256": digest,
        "backup_job": "influxdb-backup-manual-163550",
        "token_in_report": False,
    }
