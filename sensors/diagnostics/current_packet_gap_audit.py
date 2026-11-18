"""Read-only current packet continuity audit for the two live sensor stores."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

from sensors.chirpstack.sensor_store_frame_identity import (
    FrameIdentity,
    match_frame_identities,
)
from sensors.chirpstack.sensor_store_frame_reads import read_thingsboard_frames
from common.values.time_helpers import rfc3339_timestamp_ms as parse_timestamp

from sensors.chirpstack.sensor_store_reconciliation_job import (
    _connect_postgres,
    _connect_thingsboard,
)
from sensors.influxdb.fleet_backfill_sources import read_thingsboard_devices


def _timestamp(value_ms: int) -> str:
    return (
        datetime.fromtimestamp(value_ms / 1000, tz=timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _frame_record(frame: FrameIdentity) -> dict[str, Any]:
    return {
        "timestamp": _timestamp(frame.timestamp_ms),
        "timestamp_ms": frame.timestamp_ms,
        "frame_counter": frame.frame_counter,
    }


def _counter_continuity(frames: list[FrameIdentity]) -> dict[str, int | None]:
    missing = 0
    gaps = 0
    resets = 0
    duplicates = 0
    previous: int | None = None
    for frame in sorted(frames):
        current = frame.frame_counter
        if previous is not None:
            if current == previous:
                duplicates += 1
            elif current < previous:
                resets += 1
            elif current > previous + 1:
                gaps += 1
                missing += current - previous - 1
        previous = current
    return {
        "first_frame_counter": frames[0].frame_counter if frames else None,
        "last_frame_counter": frames[-1].frame_counter if frames else None,
        "counter_gap_count": gaps,
        "counter_proven_missing_uplinks": missing,
        "counter_resets": resets,
        "duplicate_counters": duplicates,
    }


def main() -> int:
    start_ms = parse_timestamp(os.environ["PACKET_AUDIT_START"])
    end_ms = parse_timestamp(os.environ["PACKET_AUDIT_END"])
    thingsboard = _connect_thingsboard()
    archive = _connect_postgres(readonly=True)
    try:
        for connection in (thingsboard, archive):
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL max_parallel_workers_per_gather = 0")
        sources = read_thingsboard_devices(thingsboard)
        by_eui = {
            str(item["dev_eui"]).lower(): item for item in sources if item.get("dev_eui")
        }
        by_name = {str(item["name"]): item for item in sources}
        with thingsboard.cursor() as cursor:
            cursor.execute("SELECT key_id FROM key_dictionary WHERE key = 'f_cnt'")
            frame_counter_row = cursor.fetchone()
        if frame_counter_row is None:
            raise RuntimeError("ThingsBoard has no f_cnt telemetry key")
        frame_counter_key = int(frame_counter_row[0])
        with archive.cursor() as cursor:
            cursor.execute(
                """
                SELECT dev_eui, min(device_name), min(application_name)
                FROM chirpstack.uplinks
                WHERE observed_at_ns >= %s AND observed_at_ns < %s
                  AND f_cnt IS NOT NULL
                  AND sources @> ARRAY['chirpstack_http']::text[]
                GROUP BY dev_eui
                ORDER BY min(device_name), dev_eui
                """,
                (start_ms * 1_000_000, end_ms * 1_000_000),
            )
            inventory = list(cursor)

        devices: list[dict[str, Any]] = []
        for dev_eui, device_name, application_name in inventory:
            source = by_eui.get(str(dev_eui).lower()) or by_name.get(str(device_name))
            with archive.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT observed_at_ns / 1000000, f_cnt
                    FROM chirpstack.uplinks
                    WHERE dev_eui = %s
                      AND observed_at_ns >= %s AND observed_at_ns < %s
                      AND f_cnt IS NOT NULL
                      AND sources @> ARRAY['chirpstack_http']::text[]
                    ORDER BY observed_at_ns
                    """,
                    (dev_eui, start_ms * 1_000_000, end_ms * 1_000_000),
                )
                archive_frames = [
                    FrameIdentity(int(timestamp_ms), int(counter))
                    for timestamp_ms, counter in cursor
                ]
            if source is None:
                devices.append(
                    {
                        "device_name": device_name,
                        "dev_eui": dev_eui,
                        "application_name": application_name,
                        "thingsboard_source_found": False,
                        "archive_frame_count": len(archive_frames),
                        **_counter_continuity(archive_frames),
                    }
                )
                continue
            thingsboard_frames = read_thingsboard_frames(
                thingsboard,
                device_id=str(source["id"]),
                frame_counter_key=frame_counter_key,
                start_ms=start_ms,
                end_ms=end_ms,
            )
            matched, thingsboard_only, archive_only = match_frame_identities(
                thingsboard_frames,
                archive_frames,
            )
            devices.append(
                {
                    "device_name": device_name,
                    "dev_eui": dev_eui,
                    "application_name": application_name,
                    "thingsboard_source_found": True,
                    "thingsboard_frame_count": len(thingsboard_frames),
                    "archive_frame_count": len(archive_frames),
                    "matched_frame_count": len(matched),
                    "thingsboard_only_frame_count": len(thingsboard_only),
                    "archive_only_frame_count": len(archive_only),
                    "thingsboard_only_frame_samples": [
                        _frame_record(item) for item in thingsboard_only[:25]
                    ],
                    "archive_only_frame_samples": [
                        _frame_record(item) for item in archive_only[:25]
                    ],
                    **_counter_continuity(archive_frames),
                }
            )

        report = {
            "schema_version": 1,
            "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "window_start": _timestamp(start_ms),
            "window_end": _timestamp(end_ms),
            "scope": "ThingsBoard f_cnt versus direct ChirpStack PostgreSQL archive",
            "device_count": len(devices),
            "matched_frame_count": sum(item.get("matched_frame_count", 0) for item in devices),
            "thingsboard_only_frame_count": sum(
                item.get("thingsboard_only_frame_count", 0) for item in devices
            ),
            "archive_only_frame_count": sum(
                item.get("archive_only_frame_count", 0) for item in devices
            ),
            "counter_gap_count": sum(item.get("counter_gap_count", 0) for item in devices),
            "counter_proven_missing_uplinks": sum(
                item.get("counter_proven_missing_uplinks", 0) for item in devices
            ),
            "all_cross_store_frames_match": all(
                item.get("thingsboard_source_found")
                and item.get("thingsboard_only_frame_count") == 0
                and item.get("archive_only_frame_count") == 0
                for item in devices
            ),
            "devices": devices,
            "credentials_in_report": False,
        }
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["all_cross_store_frames_match"] else 2
    finally:
        archive.close()
        thingsboard.close()


if __name__ == "__main__":
    raise SystemExit(main())
