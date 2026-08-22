#!/usr/bin/env python3
"""Compose guarded Dragino numeric history materialization, apply, and replay modes."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError

import grpc

from dashboard.influxdb.dragino_numeric_materialization import (
    DraginoMaterializationSettings,
    materialize_numeric_history,
)
from dashboard.influxdb.dragino_numeric_mutation import (
    DraginoMutationSettings,
    apply_numeric_history,
    replay_numeric_history,
)
from dashboard.influxdb.dragino_numeric_planning import HISTORY_START
from dashboard.influxdb.fleet_backfill_influx import DEFAULT_BUCKET, DEFAULT_ORG
from scripts.json_helpers import write_json
from scripts.incluster_runtime import require_incluster_runtime


def main() -> int:
    """Materialize by default or explicitly apply/replay a verified recovery artifact."""

    require_incluster_runtime("Dragino numeric history rebuild")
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
    parser.add_argument(
        "--standby-url",
        default="http://influxdb-standby.nrp-thingsboard.svc.cluster.local",
    )
    parser.add_argument("--influx-token-env", default="INFLUXDB_TOKEN")
    parser.add_argument("--org", default=DEFAULT_ORG)
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument(
        "--tb-host",
        default="thingsboard-native-postgres-r.nrp-thingsboard.svc.cluster.local",
    )
    parser.add_argument("--tb-port", type=int, default=5432)
    parser.add_argument("--tb-db", default="thingsboard")
    parser.add_argument("--tb-user", default="thingsboard")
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

        mutation_settings = DraginoMutationSettings(
            influx_url=args.influx_url,
            standby_url=args.standby_url,
            org=args.org,
            bucket=args.bucket,
            batch_lines=args.batch_lines,
            delete_timeout=args.delete_timeout,
            output=args.output,
            report=args.report,
        )
        if args.apply:
            result = apply_numeric_history(mutation_settings, token)
        elif args.replay:
            result = replay_numeric_history(mutation_settings, token)
        else:
            if not tb_password:
                raise ValueError(f"{args.tb_password_env} is required")
            result = materialize_numeric_history(
                DraginoMaterializationSettings(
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
                    output=args.output,
                ),
                token,
                tb_password,
            )
        write_json(args.report, result, create_parents=True, sort_keys=True)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (grpc.RpcError, HTTPError, URLError, OSError, ValueError) as error:
        print(f"Dragino numeric history rebuild failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
