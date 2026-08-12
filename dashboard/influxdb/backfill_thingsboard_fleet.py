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
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any
from urllib.error import HTTPError, URLError

import grpc
import psycopg2

from dashboard.chirpstack.client import load_settings
from dashboard.influxdb.fleet_backfill_influx import (
    DEFAULT_BUCKET,
    DEFAULT_ORG,
    frame_times,
    merge_frame_times,
    payload_presence,
    write_points,
)
from dashboard.influxdb.fleet_backfill_packets import build_packets
from dashboard.influxdb.fleet_backfill_planning import (
    PlannedPoint,
    flux_timestamp,
    parse_timestamp,
    plan_missing_points,
)
from dashboard.influxdb.fleet_backfill_sources import (
    discover_chirpstack_targets,
    match_sources,
    read_telemetry_rows,
    read_thingsboard_devices,
    telemetry_key_ids,
)
from scripts.json_helpers import write_json


DEFAULT_START = "2026-07-31T16:08:00Z"
FULL_HISTORY_DEVICES = frozenset({"EM300-DI"})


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
        start_ms = parse_timestamp(args.start)
        end_ms = parse_timestamp(args.end)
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
        targets = discover_chirpstack_targets(load_settings(args.chirpstack_env))
        source_matches, missing_sources = match_sources(
            targets, read_thingsboard_devices(connection)
        )
        current_telemetry_key_ids = telemetry_key_ids(connection)

        frames = frame_times(args.influx_url, token, args.org, args.bucket, start_ms, end_ms)
        presence = payload_presence(
            args.influx_url, token, args.org, args.bucket, start_ms, end_ms
        )
        for device_name in FULL_HISTORY_DEVICES:
            merge_frame_times(
                frames,
                frame_times(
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
                payload_presence(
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
                read_telemetry_rows(
                    connection,
                    device_id=device_id,
                    key_ids=current_telemetry_key_ids,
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
                    "source_start": flux_timestamp(source_start),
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
            statuses = write_points(
                args.influx_url,
                token,
                args.org,
                args.bucket,
                all_points,
                args.batch_lines,
            )
            post_write_presence = payload_presence(
                args.influx_url,
                token,
                args.org,
                args.bucket,
                start_ms,
                end_ms,
            )
            for device_name in FULL_HISTORY_DEVICES:
                post_write_presence.update(
                    payload_presence(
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
            "window_start": flux_timestamp(start_ms),
            "window_end": flux_timestamp(end_ms),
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
