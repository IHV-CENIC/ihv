#!/usr/bin/env python3
"""Compose the read-only EM300-DI provider audit and persist its redacted report."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError

import grpc

from dashboard.chirpstack.client import load_settings
from dashboard.chirpstack.em300_di_audit_chirpstack import ChirpStackEm300Reader
from dashboard.chirpstack.em300_di_audit_contract import build_report
from dashboard.chirpstack.em300_di_audit_influxdb import collect_influxdb
from dashboard.chirpstack.em300_di_audit_thingsboard import collect_thingsboard
from scripts.json_helpers import write_json
from scripts.time_helpers import rfc3339_timestamp_ms, utc_now_iso
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


def main() -> int:
    """Run the live read-only audit and write its secret-redacted report.

    Returns:
        Zero after writing a complete report, or one when a provider or contract check fails.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--chirpstack-env", type=Path, default=Path(".env"))
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("dashboard/chirpstack/reconciliation/em300-di-audit.json"),
    )
    args = parser.parse_args()
    recorded_at = utc_now_iso()
    recorded_at_ms = rfc3339_timestamp_ms(recorded_at)
    try:
        settings = load_settings(args.chirpstack_env)
        chirpstack, last_seen_ms = ChirpStackEm300Reader(settings).collect()
        report = build_report(
            chirpstack=chirpstack,
            thingsboard=collect_thingsboard(
                args.thingsboard_config,
                chirpstack_last_seen_ms=last_seen_ms,
                recorded_at_ms=recorded_at_ms,
            ),
            influxdb=collect_influxdb(settings),
            recorded_at=recorded_at,
        )
    except (grpc.RpcError, HTTPError, URLError, OSError, ValueError) as error:
        print(f"EM300-DI audit failed: {error}", file=sys.stderr)
        return 1
    write_json(args.report, report, create_parents=True, sort_keys=True)
    print(f"EM300-DI audit: {report['diagnosis']['result']}")
    print(f"Latest ThingsBoard uplink: {report['thingsboard']['latest_uplink_at']}")
    print(f"Report: {args.report}")
    return 0


__all__ = ["main"]


if __name__ == "__main__":
    raise SystemExit(main())
