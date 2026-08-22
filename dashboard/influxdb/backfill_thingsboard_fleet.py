#!/usr/bin/env python3
"""Run the fleet-wide ThingsBoard-to-Influx missing-payload backfill.

This package command owns arguments, environment credentials, report persistence, and terminal
diagnostics. Live source discovery, timestamp-safe planning, optional mutation, verification,
and report assembly belong to the direct fleet-backfill contract, execution, and reporting
owners.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError

import grpc

from dashboard.influxdb.fleet_backfill_contracts import (
    FleetBackfillSettings as _FleetBackfillSettings,
)
from dashboard.influxdb.fleet_backfill_execution import (
    execute_fleet_backfill as _execute_fleet_backfill,
)
from dashboard.influxdb.fleet_backfill_influx import (
    DEFAULT_BUCKET as _DEFAULT_BUCKET,
    DEFAULT_ORG as _DEFAULT_ORG,
)
from scripts.json_helpers import write_json as _write_json
from scripts.incluster_runtime import require_incluster_runtime
from scripts.time_helpers import utc_now_iso


_DEFAULT_START = "2026-07-31T16:08:00Z"


def main() -> int:
    """Parse credentials and settings, execute the backfill, and persist its report.

    Returns:
        ``0`` after a successful dry-run or apply, otherwise ``1`` after a concise diagnostic.
    """

    require_incluster_runtime("ThingsBoard-to-Influx fleet backfill")
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--chirpstack-env",
        type=Path,
        default=Path("/var/run/secrets/ihv/chirpstack.env"),
    )
    parser.add_argument(
        "--influx-url",
        default=(
            "http://nrp-thingsboard-influxdb-influxdb2.nrp-thingsboard.svc.cluster.local"
        ),
    )
    parser.add_argument("--influx-token-env", default="INFLUXDB_TOKEN")
    parser.add_argument("--org", default=_DEFAULT_ORG)
    parser.add_argument("--bucket", default=_DEFAULT_BUCKET)
    parser.add_argument(
        "--tb-host",
        default="thingsboard-native-postgres-r.nrp-thingsboard.svc.cluster.local",
    )
    parser.add_argument("--tb-port", type=int, default=5432)
    parser.add_argument("--tb-db", default="thingsboard")
    parser.add_argument("--tb-user", default="thingsboard")
    parser.add_argument("--tb-password-env", default="TB_PG_PASSWORD")
    parser.add_argument("--start", default=_DEFAULT_START)
    parser.add_argument(
        "--end",
        default=utc_now_iso(),
    )
    parser.add_argument("--batch-lines", type=int, default=2_500)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument(
        "--replay-existing",
        action="store_true",
        help="rewrite all source points idempotently so direct replication can reseed standby",
    )
    parser.add_argument(
        "--device",
        action="append",
        default=[],
        help="Backfill only this exact device name; repeat for multiple devices",
    )
    parser.add_argument(
        "--no-group-writes-by-day",
        action="store_true",
        help="batch by measurement only after a reviewed broad repair plan",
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
        report = _execute_fleet_backfill(
            _FleetBackfillSettings(
                chirpstack_env=args.chirpstack_env,
                influx_url=args.influx_url,
                org=args.org,
                bucket=args.bucket,
                tb_host=args.tb_host,
                tb_port=args.tb_port,
                tb_db=args.tb_db,
                tb_user=args.tb_user,
                start=args.start,
                end=args.end,
                batch_lines=args.batch_lines,
                apply=args.apply,
                replay_existing=args.replay_existing,
                device_names=tuple(args.device),
                group_writes_by_day=not args.no_group_writes_by_day,
            ),
            token,
            tb_password,
        )
        _write_json(args.report, report, create_parents=True, sort_keys=True)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    except (grpc.RpcError, HTTPError, URLError, OSError, ValueError) as error:
        print(f"Fleet InfluxDB backfill failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
