"""Materialize typed Dragino history from ThingsBoard without mutating InfluxDB.

The materializer reads the exact eight SE01-LS/SE0X-LS sources, preserves safe existing Influx
event timestamps when frame counters correlate, and writes a hash-addressed gzip artifact for
later separately authorized mutation.

The direct planning and source modules own numeric packet policy and ThingsBoard cursor
mechanics. This owner retains live discovery, concurrent target materialization, artifact
assembly, hashing, invariants, and credential-free reporting.
"""

from __future__ import annotations

from collections import Counter
import concurrent.futures
from dataclasses import dataclass
from datetime import datetime, timezone
import gzip
import hashlib
from pathlib import Path
import shutil
from typing import Any

import psycopg2

from dashboard.chirpstack.client import load_settings
from dashboard.influxdb.fleet_backfill_influx import frame_times, merge_frame_times
from dashboard.influxdb.fleet_backfill_packets import (
    ChirpStackTarget,
    SourceValue,
    source_value_from_columns,
)
from dashboard.influxdb.fleet_backfill_planning import flux_timestamp, parse_timestamp
from dashboard.influxdb.fleet_backfill_sources import (
    discover_chirpstack_targets,
    match_sources,
    read_thingsboard_devices,
)
from dashboard.influxdb.dragino_numeric_planning import plan_numeric_packet
from dashboard.influxdb.dragino_numeric_sources import (
    numeric_source_key_ids,
    stream_numeric_rows,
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

    packet_plan = plan_numeric_packet(
        target,
        timestamp_ms=timestamp_ms,
        values=values,
        frame_times=frames,
    )
    if packet_plan is None:
        return
    counts[f"{packet_plan.timestamp_source}_timestamp_points"] += len(packet_plan.lines)
    for planned_line in packet_plan.lines:
        output.write((planned_line.line + "\n").encode())
        counts[f"measurement:{planned_line.measurement}"] += 1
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
    source_keys = numeric_source_key_ids(connection)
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
            for key, timestamp_ms, dbl_v, long_v, str_v, bool_v in stream_numeric_rows(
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
