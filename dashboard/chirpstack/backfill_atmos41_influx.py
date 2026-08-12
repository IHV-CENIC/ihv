#!/usr/bin/env python3
"""Backfill the bounded ATMOS 41 InfluxDB payload gap from ThingsBoard.

The source timestamps are the surviving ThingsBoard timestamps. Before the outage they match
4,668 paired InfluxDB packet timestamps exactly at millisecond precision. After the ChirpStack
4.13-to-4.19 upgrade they differ from paired InfluxDB timestamps by small, non-constant sink
latencies, so applying one synthetic offset would reduce rather than improve fidelity.

Only packet-payload measurements whose values, timestamps, and complete InfluxDB tag set remain
recoverable are written. ``device_uplink`` is intentionally excluded because ThingsBoard did
not retain the per-packet frequency tag used by the canonical InfluxDB series.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import grpc

from dashboard.chirpstack.client import load_settings
from dashboard.chirpstack.sync_influxdb_integration_token import (
    InfluxIntegrationSynchronizer,
)
from dashboard.thingsboard.thingsboard_api import load_authenticated_session
from dashboard.thingsboard.thingsboard_device_queries import device_id, fetch_device_infos
from dashboard.thingsboard.thingsboard_telemetry_reads import fetch_timeseries_rows
from scripts.json_helpers import write_json


APPLICATION_NAME = "SDI-12-LS"
DEVICE_NAME = "SDI-12-LS-US915-3"
DEV_EUI = "a8404166ab5c5efb"
EXPECTED_PACKET_COUNT = 10_486
FIRST_RETAINED_TIMESTAMP_MS = 1_785_514_093_800
LAST_RETAINED_TIMESTAMP_MS = 1_786_288_958_607
QUERY_START_MS = 1_785_514_063_805
QUERY_END_MS = 1_786_290_158_382

PAYLOAD_FIELDS = {
    "data_BatV": ("device_frmpayload_data_BatV", "float"),
    "data_EXTI_Trigger": ("device_frmpayload_data_EXTI_Trigger", "string"),
    "data_Node_type": ("device_frmpayload_data_Node_type", "string"),
    "data_Payver": ("device_frmpayload_data_Payver", "float"),
    "data_data_sum": ("device_frmpayload_data_data_sum", "string"),
}
SOURCE_KEYS = (*PAYLOAD_FIELDS, "f_port")


def _escape_measurement(value: str) -> str:
    """Escape one Influx line-protocol measurement name."""

    return value.replace("\\", "\\\\").replace(",", "\\,").replace(" ", "\\ ")


def _escape_tag(value: str) -> str:
    """Escape one Influx line-protocol tag key or value."""

    return (
        value.replace("\\", "\\\\").replace(",", "\\,").replace("=", "\\=").replace(" ", "\\ ")
    )


def _field_value(value: object, kind: str) -> str:
    """Render one validated string or finite floating-point field value."""

    if kind == "string":
        # ChirpStack's canonical pre-outage Influx series strips carriage returns while
        # retaining a trailing line-feed emitted by some SDI-12 payloads.
        escaped = str(value).replace("\r", "").replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    if kind == "float":
        try:
            number = float(value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"Influx float field is invalid: {value!r}") from error
        if not math.isfinite(number):
            raise ValueError(f"Influx float field must be finite: {value!r}")
        return str(number)
    raise ValueError(f"Unsupported Influx field kind: {kind}")


def _rows_by_timestamp(
    rows: Sequence[Mapping[str, object]],
    *,
    key: str,
) -> dict[int, object]:
    """Index one ThingsBoard key by unique integer timestamp."""

    indexed: dict[int, object] = {}
    for row in rows:
        timestamp = row.get("ts")
        if not isinstance(timestamp, int) or row.get("value") is None:
            raise ValueError(f"ThingsBoard {key} contains a malformed row")
        if timestamp in indexed:
            raise ValueError(f"ThingsBoard {key} contains duplicate timestamp {timestamp}")
        indexed[timestamp] = row["value"]
    return indexed


def validate_source_rows(
    payload: Mapping[str, Sequence[Mapping[str, object]]],
) -> dict[str, dict[int, object]]:
    """Require complete, timestamp-aligned payload rows across the bounded outage."""

    indexed = {key: _rows_by_timestamp(payload.get(key, ()), key=key) for key in SOURCE_KEYS}
    timestamp_sets = {key: set(values) for key, values in indexed.items()}
    expected_timestamps = timestamp_sets["data_data_sum"]
    if len(expected_timestamps) != EXPECTED_PACKET_COUNT:
        raise ValueError(
            "ATMOS source packet count changed: "
            f"expected {EXPECTED_PACKET_COUNT}, found {len(expected_timestamps)}"
        )
    if min(expected_timestamps) != FIRST_RETAINED_TIMESTAMP_MS:
        raise ValueError("ATMOS source first timestamp changed")
    if max(expected_timestamps) != LAST_RETAINED_TIMESTAMP_MS:
        raise ValueError("ATMOS source last timestamp changed")
    mismatched = [key for key in PAYLOAD_FIELDS if timestamp_sets[key] != expected_timestamps]
    if mismatched:
        raise ValueError(
            "ATMOS payload keys do not share exact timestamp parity: " + ", ".join(mismatched)
        )
    if not expected_timestamps.issubset(timestamp_sets["f_port"]):
        raise ValueError("ATMOS FPort rows do not cover every retained payload timestamp")
    if {str(indexed["f_port"][timestamp]) for timestamp in expected_timestamps} != {"2"}:
        raise ValueError("ATMOS outage payloads do not all use FPort 2")
    return indexed


def build_line_protocol(
    payload: Mapping[str, Sequence[Mapping[str, object]]],
) -> list[str]:
    """Build canonical packet-payload points at the retained source timestamps."""

    indexed = validate_source_rows(payload)
    timestamps = sorted(indexed["data_data_sum"])
    lines: list[str] = []
    for timestamp in timestamps:
        tags = {
            "application_name": APPLICATION_NAME,
            "dev_eui": DEV_EUI,
            "device_name": DEVICE_NAME,
            "f_port": str(indexed["f_port"][timestamp]),
        }
        rendered_tags = ",".join(
            f"{_escape_tag(key)}={_escape_tag(value)}" for key, value in tags.items()
        )
        for source_key, (measurement, field_kind) in PAYLOAD_FIELDS.items():
            lines.append(
                f"{_escape_measurement(measurement)},{rendered_tags} "
                f"value={_field_value(indexed[source_key][timestamp], field_kind)} "
                f"{timestamp}"
            )
    return lines


def _source_payload(config_path: Path) -> dict[str, list[dict[str, Any]]]:
    """Fetch the exact retained ThingsBoard payload window for the ATMOS device."""

    session = load_authenticated_session(config_path)
    matches = [
        item
        for item in fetch_device_infos(session, page_size=100)
        if item.get("name") == DEVICE_NAME
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one ThingsBoard {DEVICE_NAME} device, found {len(matches)}"
        )
    current_device_id = device_id(matches[0])
    if current_device_id is None:
        raise ValueError(f"ThingsBoard {DEVICE_NAME} device has no ID")
    return fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=SOURCE_KEYS,
        start_ts=QUERY_START_MS,
        end_ts=QUERY_END_MS,
        limit=20_000,
    )


def _integration(env_file: Path) -> Any:
    """Return the unique live SDI-12-LS InfluxDB integration."""

    integrations = [
        item
        for name, item in InfluxIntegrationSynchronizer(load_settings(env_file)).integrations()
        if name == APPLICATION_NAME
    ]
    if len(integrations) != 1:
        raise ValueError(
            f"Expected one {APPLICATION_NAME} InfluxDB integration, found {len(integrations)}"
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
        request = Request(
            endpoint,
            data=body,
            headers={
                "Authorization": f"Token {integration.token}",
                "Content-Type": "text/plain; charset=utf-8",
            },
            method="POST",
        )
        with urlopen(request, timeout=30) as response:
            statuses.append(response.status)
        if statuses[-1] != 204:
            raise ValueError(f"InfluxDB backfill returned HTTP {statuses[-1]}")
    return statuses


def build_report(*, apply: bool, line_count: int, statuses: Iterable[int]) -> dict[str, Any]:
    """Build a credential-free backfill report."""

    status_list = list(statuses)
    return {
        "schema_version": 1,
        "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "device": DEVICE_NAME,
        "dev_eui": DEV_EUI,
        "source": "ThingsBoard retained telemetry",
        "timestamp_policy": "ThingsBoard timestamp used without synthetic offset",
        "packet_count": EXPECTED_PACKET_COUNT,
        "measurement_count": len(PAYLOAD_FIELDS),
        "point_count": line_count,
        "measurements": [value[0] for value in PAYLOAD_FIELDS.values()],
        "first_timestamp_ms": FIRST_RETAINED_TIMESTAMP_MS,
        "last_timestamp_ms": LAST_RETAINED_TIMESTAMP_MS,
        "apply": apply,
        "write_batch_count": len(status_list),
        "write_http_statuses": sorted(set(status_list)),
        "excluded": {
            "device_uplink": (
                "ThingsBoard did not retain the canonical per-packet frequency tag"
            ),
            "counter_only_frame_70675": (
                "No packet-payload measurements survived for this uplink"
            ),
            "device_status": "Outside the bounded packet-payload reconciliation scope",
        },
    }


def main() -> int:
    """Plan or explicitly apply the bounded ATMOS packet-payload backfill."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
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
    try:
        if args.report.exists():
            existing = json.loads(args.report.read_text(encoding="utf-8"))
            if isinstance(existing, dict) and existing.get("apply") is True:
                raise ValueError(
                    "Refusing to overwrite an applied ATMOS backfill report; "
                    "choose a different --report path"
                )
        lines = build_line_protocol(_source_payload(args.thingsboard_config))
        statuses: list[int] = []
        if args.apply:
            statuses = _write_batches(
                _integration(args.env_file),
                lines,
                args.batch_lines,
            )
        report = build_report(
            apply=args.apply,
            line_count=len(lines),
            statuses=statuses,
        )
    except (grpc.RpcError, HTTPError, URLError, OSError, ValueError) as error:
        print(f"ATMOS InfluxDB backfill failed: {error}", file=sys.stderr)
        return 1
    write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["build_line_protocol", "build_report", "validate_source_rows"]
