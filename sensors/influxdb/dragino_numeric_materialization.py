"""Materialize typed Dragino history from ThingsBoard without mutating InfluxDB.

The materializer reads the exact eight SE01-LS/SE0X-LS sources, preserves safe existing Influx
event timestamps when frame counters correlate, and writes a hash-addressed gzip artifact for
later separately authorized mutation.

The direct planning and source modules own numeric packet policy and ThingsBoard cursor
mechanics. The artifact owner manages worker connections, concurrent gzip parts, deterministic
assembly, and cleanup. This owner retains live discovery, frame lookup, hashing, invariants,
and credential-free reporting.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg2

from sensors.chirpstack.client import load_settings
from sensors.influxdb.dragino_numeric_artifact import (
    NumericArtifactPlan as _NumericArtifactPlan,
    assemble_numeric_artifact,
)
from sensors.influxdb.fleet_backfill_influx import frame_times, merge_frame_times
from sensors.influxdb.fleet_backfill_sources import (
    discover_chirpstack_targets,
    match_sources,
    read_thingsboard_devices,
)
from sensors.influxdb.dragino_numeric_sources import numeric_source_key_ids
from common.io.file_hashes import sha256_file
from common.values.time_helpers import (
    format_unix_timestamp_ms,
    rfc3339_timestamp_ms,
    utc_now_iso,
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


def _connect_thingsboard(
    settings: DraginoMaterializationSettings,
    tb_password: str,
) -> Any:
    """Open one bounded ThingsBoard PostgreSQL connection.

    Args:
        settings: ThingsBoard host, port, database, and user settings.
        tb_password: ThingsBoard PostgreSQL password.

    Returns:
        Open psycopg-compatible connection with the materialization timeout.
    """

    return psycopg2.connect(
        host=settings.tb_host,
        port=settings.tb_port,
        dbname=settings.tb_db,
        user=settings.tb_user,
        password=tb_password,
        connect_timeout=20,
    )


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

    start_ms = rfc3339_timestamp_ms(settings.start)
    end_ms = rfc3339_timestamp_ms(settings.end)
    targets = [
        target
        for target in discover_chirpstack_targets(load_settings(settings.chirpstack_env))
        if target.device_name.startswith(("SE01-LS-", "SE0X-LS-"))
    ]
    connection = _connect_thingsboard(settings, tb_password)
    try:
        matches, missing = match_sources(targets, read_thingsboard_devices(connection))
        if missing or len(matches) != 8:
            raise ValueError(f"expected 8 mapped Dragino sources; missing={missing}")
        source_keys = numeric_source_key_ids(connection)
    finally:
        connection.close()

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

    counts = assemble_numeric_artifact(
        settings.output,
        _NumericArtifactPlan(
            targets=targets,
            matches=matches,
            source_keys=source_keys,
            start_ms=start_ms,
            end_ms=end_ms,
            frames=frames,
        ),
        connection_factory=lambda: _connect_thingsboard(settings, tb_password),
    )

    digest = sha256_file(settings.output)
    measurements = {
        key.removeprefix("measurement:"): value
        for key, value in sorted(counts.items())
        if key.startswith("measurement:")
    }
    if not measurements or counts["line_count"] != sum(measurements.values()):
        raise ValueError("numeric history materialization count invariant failed")
    return {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "apply": False,
        "type_contract": {
            "ThingsBoard": "dbl_v or long_v only",
            "ChirpStack": "JavaScript number",
            "InfluxDB": "float",
        },
        "window_start": format_unix_timestamp_ms(start_ms),
        "window_end": format_unix_timestamp_ms(end_ms),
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
