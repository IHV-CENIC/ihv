#!/usr/bin/env python3
"""Safely probe one Milesight device for one stored historical observation."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

import grpc

from dashboard.chirpstack.client import ChirpStackClient, load_settings
from dashboard.chirpstack.history_recovery import (
    DownlinkQuery,
    MilesightFamily,
    decode_milesight_history,
    milesight_time_point_query,
    milesight_time_range_query,
    parse_utc_timestamp,
)
from scripts.json_helpers import write_json


def _captured_uplink(body: dict[str, Any], raw: bytes) -> dict[str, Any]:
    """Return the secret-free fields needed for later reconciliation."""

    return {
        "time": body.get("time"),
        "f_cnt": body.get("fCnt"),
        "f_port": body.get("fPort"),
        "data": raw.hex(),
        "object": body.get("object"),
    }


def _captured_delivery_event(description: str, body: dict[str, Any]) -> dict[str, Any]:
    """Return redacted confirmed-downlink or gateway-transmission evidence."""

    return {
        "description": description,
        "time": body.get("time"),
        "queue_item_id": body.get("queueItemId"),
        "acknowledged": body.get("acknowledged"),
        "f_cnt_down": body.get("fCntDown"),
        "gateway_id": body.get("gatewayId"),
    }


def _precedes_capture(body: dict[str, Any], capture_started_at: datetime) -> bool:
    """Reject retained uplinks emitted before this probe began."""

    value = body.get("time")
    if not isinstance(value, str):
        return False
    try:
        emitted_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return emitted_at.astimezone(timezone.utc) < capture_started_at


def _probe_query(
    *,
    client: ChirpStackClient,
    dev_eui: str,
    family: MilesightFamily,
    query: DownlinkQuery,
    response_type: int,
    query_fields: dict[str, int],
    expected_records: int,
    capture_timeout: float,
    confirmed: bool,
) -> dict[str, Any]:
    """Enqueue one bounded query and capture correlated response evidence."""

    queue_count = client.queue_count(dev_eui)
    if queue_count:
        raise ValueError(f"Device queue is not empty: {queue_count} item(s)")
    events = client.stream_device_events(dev_eui, timeout=capture_timeout)
    capture_started_at = datetime.now(timezone.utc)
    queue_item_id = client.enqueue(dev_eui, query, confirmed=confirmed)
    report: dict[str, Any] = {
        "tenant": client.tenant_name(),
        "dev_eui": dev_eui,
        "family": family.value,
        **query_fields,
        "queue_item_id": queue_item_id,
        "query_payload": query.payload.hex(),
        "confirmed": confirmed,
        "confirmed_acknowledged": None,
        "delivery_events": [],
        "uplinks": [],
        "decoded_records": [],
        "stream_status": "waiting",
    }
    terminal_response = False
    try:
        for event in events:  # type: ignore[union-attr]
            body = json.loads(event.body)
            if event.description in {"ack", "txack"}:
                captured = _captured_delivery_event(event.description, body)
                if captured["queue_item_id"] == queue_item_id:
                    report["delivery_events"].append(captured)
                    if event.description == "ack":
                        report["confirmed_acknowledged"] = body.get("acknowledged") is True
                        if terminal_response:
                            break
                continue
            if event.description != "up":
                continue
            if _precedes_capture(body, capture_started_at):
                continue
            raw = base64.b64decode(body.get("data", ""))
            command_prefix = bytes((0xFC, response_type))
            if not (raw.startswith(command_prefix) or raw.startswith(b"\x20\xce")):
                continue
            report["uplinks"].append(_captured_uplink(body, raw))
            if raw.startswith(b"\x20\xce"):
                records = decode_milesight_history(family, raw)
                report["decoded_records"].extend(
                    {"ts": record.timestamp_ms, "values": record.values} for record in records
                )
                report["stream_status"] = "history-received"
                terminal_response = len(report["decoded_records"]) >= expected_records
            elif raw == command_prefix + b"\x00":
                report["stream_status"] = "query-accepted"
            elif raw in {command_prefix + b"\x01", command_prefix + b"\x02"}:
                report["stream_status"] = "invalid-time" if raw[-1] == 1 else "no-data"
                terminal_response = True
            if terminal_response and (
                not confirmed or report["confirmed_acknowledged"] is True
            ):
                break
    except grpc.RpcError as error:
        if report["stream_status"] != "history-received":
            report["stream_status"] = error.code().name.lower()
    finally:
        events.cancel()  # type: ignore[union-attr]
    report["queue_items_after_capture"] = client.queue_count(dev_eui)
    return report


def probe(
    *,
    client: ChirpStackClient,
    dev_eui: str,
    family: MilesightFamily,
    timestamp: int,
    capture_timeout: float,
    confirmed: bool,
) -> dict[str, Any]:
    """Enqueue one time-point query and capture its result or bounded timeout."""

    return _probe_query(
        client=client,
        dev_eui=dev_eui,
        family=family,
        query=milesight_time_point_query(timestamp),
        response_type=0x6B,
        query_fields={"query_timestamp": timestamp},
        expected_records=1,
        capture_timeout=capture_timeout,
        confirmed=confirmed,
    )


def probe_range(
    *,
    client: ChirpStackClient,
    dev_eui: str,
    family: MilesightFamily,
    start: int,
    end: int,
    capture_timeout: float,
    confirmed: bool,
) -> dict[str, Any]:
    """Probe an inclusive range no wider than 20 minutes at a 10-minute cadence."""

    maximum_window_seconds = 20 * 60
    if end - start > maximum_window_seconds:
        raise ValueError("Milesight diagnostic range must not exceed 20 minutes")
    expected_records = (end - start) // (10 * 60) + 1
    return _probe_query(
        client=client,
        dev_eui=dev_eui,
        family=family,
        query=milesight_time_range_query(start, end),
        response_type=0x6C,
        query_fields={"query_start": start, "query_end": end},
        expected_records=expected_records,
        capture_timeout=capture_timeout,
        confirmed=confirmed,
    )


def main() -> int:
    """Plan a probe by default and mutate ChirpStack only with explicit ``--enqueue``."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--dev-eui", required=True)
    parser.add_argument(
        "--family", choices=[item.value for item in MilesightFamily], required=True
    )
    parser.add_argument("--at", help="ISO-8601 observation timestamp with zone")
    parser.add_argument(
        "--from",
        dest="range_start",
        help="ISO-8601 start of a diagnostic range with zone",
    )
    parser.add_argument(
        "--to",
        dest="range_end",
        help="ISO-8601 end of a diagnostic range with zone",
    )
    parser.add_argument("--capture-timeout", type=float, default=900)
    parser.add_argument(
        "--confirmed",
        action="store_true",
        help="Require a LoRaWAN acknowledgement for delivery diagnostics",
    )
    parser.add_argument("--enqueue", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    if args.at and (args.range_start or args.range_end):
        parser.error("--at cannot be combined with --from or --to")
    if not args.at and not (args.range_start and args.range_end):
        parser.error("provide --at or both --from and --to")
    family = MilesightFamily(args.family)
    timestamp = parse_utc_timestamp(args.at) if args.at else None
    range_start = parse_utc_timestamp(args.range_start) if args.range_start else None
    range_end = parse_utc_timestamp(args.range_end) if args.range_end else None
    if timestamp is not None:
        query = milesight_time_point_query(timestamp)
        query_fields = {"query_timestamp": timestamp}
    else:
        assert range_start is not None and range_end is not None
        if range_end - range_start > 20 * 60:
            parser.error("Milesight diagnostic range must not exceed 20 minutes")
        query = milesight_time_range_query(range_start, range_end)
        query_fields = {"query_start": range_start, "query_end": range_end}
    if not args.enqueue:
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "dev_eui": args.dev_eui,
                    "family": family.value,
                    **query_fields,
                    "f_port": query.f_port,
                    "payload": query.payload.hex(),
                    "confirmed": args.confirmed,
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0
    if args.report is None:
        parser.error("--report is required with --enqueue")
    if args.capture_timeout <= 0:
        parser.error("--capture-timeout must be positive")

    try:
        client = ChirpStackClient(load_settings(args.env_file))
        if timestamp is not None:
            report = probe(
                client=client,
                dev_eui=args.dev_eui,
                family=family,
                timestamp=timestamp,
                capture_timeout=args.capture_timeout,
                confirmed=args.confirmed,
            )
        else:
            assert range_start is not None and range_end is not None
            report = probe_range(
                client=client,
                dev_eui=args.dev_eui,
                family=family,
                start=range_start,
                end=range_end,
                capture_timeout=args.capture_timeout,
                confirmed=args.confirmed,
            )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"Milesight history probe failed: {error}", file=sys.stderr)
        return 1
    write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["stream_status"] in {"history-received", "no-data"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
