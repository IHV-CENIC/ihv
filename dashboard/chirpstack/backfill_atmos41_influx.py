#!/usr/bin/env python3
"""Backfill the bounded ATMOS 41 InfluxDB payload gap from ThingsBoard.

The source timestamps are the surviving ThingsBoard timestamps. Before the outage they match
4,668 paired InfluxDB packet timestamps exactly at millisecond precision. After the ChirpStack
4.13-to-4.19 upgrade they differ from paired InfluxDB timestamps by small, non-constant sink
latencies, so applying one synthetic offset would reduce rather than improve fidelity.

Only packet-payload measurements whose values, timestamps, and complete InfluxDB tag set remain
recoverable are written. ``device_uplink`` is intentionally excluded because ThingsBoard did
not retain the per-packet frequency tag used by the canonical InfluxDB series.

The dependency-free :mod:`dashboard.influxdb.atmos41_payload_plan` owns source admission,
rendering, and report composition. This command owns live source discovery, guarded writes,
persisted report lifecycle, and CLI diagnostics.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

import grpc

from dashboard.chirpstack.application_integrations import ChirpStackIntegrationClient
from dashboard.chirpstack.client import load_settings
from dashboard.influxdb import atmos41_payload_plan as plan
from dashboard.influxdb.write_transport import post_line_protocol
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_device_queries import fetch_device_infos
from dashboard.thingsboard.thingsboard_entities import entity_id_from_item
from dashboard.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows
from scripts.json_helpers import load_json_object, run_json_report_command
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


def _source_payload(config_path: Path) -> dict[str, list[dict[str, Any]]]:
    """Fetch the exact retained ThingsBoard payload window for the ATMOS device."""

    session = load_authenticated_session(config_path)
    matches = [
        item
        for item in fetch_device_infos(session, page_size=100)
        if item.get("name") == plan.DEVICE_NAME
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one ThingsBoard {plan.DEVICE_NAME} device, found {len(matches)}"
        )
    current_device_id = entity_id_from_item(matches[0])
    if current_device_id is None:
        raise ValueError(f"ThingsBoard {plan.DEVICE_NAME} device has no ID")
    return fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=plan.SOURCE_KEYS,
        start_ts=plan.QUERY_START_MS,
        end_ts=plan.QUERY_END_MS,
        limit=20_000,
    )


def _integration(env_file: Path) -> Any:
    """Return the unique live SDI-12-LS InfluxDB integration.

    Args:
        env_file: ChirpStack connection settings file.

    Returns:
        Complete InfluxDB integration for the ATMOS application.

    Raises:
        ValueError: If the application does not have exactly one matching integration.
    """

    integrations = [
        item
        for name, item in ChirpStackIntegrationClient(
            load_settings(env_file)
        ).influxdb_integrations()
        if name == plan.APPLICATION_NAME
    ]
    if len(integrations) != 1:
        raise ValueError(
            f"Expected one {plan.APPLICATION_NAME} InfluxDB integration, "
            f"found {len(integrations)}"
        )
    return integrations[0]


def _write_batches(integration: Any, lines: Sequence[str], batch_lines: int) -> list[int]:
    """Write line protocol in bounded batches and require HTTP 204 for every batch."""

    if batch_lines <= 0:
        raise ValueError("batch_lines must be positive")
    query = urlencode(
        {
            "org": integration.organization,
            "bucket": integration.bucket,
            "precision": "ms",
        }
    )
    endpoint = f"{integration.endpoint.rstrip('/')}?{query}"
    statuses: list[int] = []
    for offset in range(0, len(lines), batch_lines):
        body = ("\n".join(lines[offset : offset + batch_lines]) + "\n").encode("utf-8")
        response = post_line_protocol(
            endpoint,
            token=integration.token,
            payload=body,
            timeout=30,
        )
        statuses.append(response.status)
        if statuses[-1] != 204:
            raise ValueError(f"InfluxDB backfill returned HTTP {statuses[-1]}")
    return statuses


def main() -> int:
    """Plan or explicitly apply the bounded ATMOS packet-payload backfill."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--batch-lines", type=int, default=2_500)
    parser.add_argument(
        "--report",
        type=Path,
        default=Path(
            "dashboard/chirpstack/reconciliation/atmos41-influx-payload-backfill.json"
        ),
    )
    args = parser.parse_args()

    def run_backfill() -> dict[str, Any]:
        """Build the guarded plan and optionally write its bounded line batches."""

        if args.report.exists():
            existing = load_json_object(args.report)
            if existing.get("apply") is True:
                raise ValueError(
                    "Refusing to overwrite an applied ATMOS backfill report; "
                    "choose a different --report path"
                )
        lines = plan.build_line_protocol(_source_payload(args.thingsboard_config))
        statuses: list[int] = []
        if args.apply:
            statuses = _write_batches(
                _integration(args.env_file),
                lines,
                args.batch_lines,
            )
        return plan.build_report(
            apply=args.apply,
            line_count=len(lines),
            statuses=statuses,
        )

    return run_json_report_command(
        run_backfill,
        output_path=args.report,
        failure_prefix="ATMOS InfluxDB backfill failed",
        handled_errors=(grpc.RpcError, HTTPError, URLError, OSError, ValueError),
    )


if __name__ == "__main__":
    raise SystemExit(main())
