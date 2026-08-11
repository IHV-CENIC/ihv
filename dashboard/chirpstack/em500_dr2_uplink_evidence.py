"""Capture and correlate post-assignment EM500 DR2 uplink evidence.

This owner selects the newest retained ChirpStack uplink after a guarded assignment boundary
and correlates it with one exact ThingsBoard RF observation. Fleet admission and report
orchestration remain in :mod:`dashboard.chirpstack.audit_em500_dr2_extension`.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import Any

import grpc

from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings
from dashboard.chirpstack.milesight_reliability_features import MilesightTarget


RF_KEYS = ("f_cnt", "dr", "rssi", "snr")
MAX_THINGSBOARD_LAG_MS = 2_000


def parse_timestamp(value: str) -> datetime:
    """Return one RFC 3339 timestamp as a timezone-aware UTC datetime.

    Args:
        value: RFC 3339 timestamp, including UTC ``Z`` form.

    Returns:
        Timezone-aware UTC timestamp.

    Raises:
        ValueError: If the timestamp is invalid.
    """

    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _iso_from_ms(value: int) -> str:
    """Return one millisecond Unix timestamp in UTC ISO-8601 form."""

    return (
        datetime.fromtimestamp(value / 1_000, timezone.utc).isoformat().replace("+00:00", "Z")
    )


def latest_uplink_after(
    settings: ChirpStackSettings,
    *,
    target: MilesightTarget,
    not_before: datetime,
    timeout_seconds: float,
) -> dict[str, Any]:
    """Return the newest retained target uplink at or after the assignment boundary.

    Args:
        settings: ChirpStack connection settings.
        target: Exact Milesight device identity.
        not_before: Inclusive assignment boundary.
        timeout_seconds: Bounded retained-event stream duration.

    Returns:
        Newest qualifying ChirpStack uplink event.

    Raises:
        grpc.RpcError: If the stream fails for a reason other than its deadline.
        ValueError: If no qualifying retained uplink exists.
    """

    latest: dict[str, Any] | None = None
    stream = ChirpStackClient(settings).stream_device_events(
        target.dev_eui,
        timeout=timeout_seconds,
    )
    try:
        for item in stream:
            if item.description != "up":
                continue
            event = json.loads(item.body)
            event_time = event.get("time") if isinstance(event, dict) else None
            if not isinstance(event_time, str) or parse_timestamp(event_time) < not_before:
                continue
            if latest is None or parse_timestamp(event_time) > parse_timestamp(latest["time"]):
                latest = event
    except grpc.RpcError as error:
        if error.code() != grpc.StatusCode.DEADLINE_EXCEEDED:
            raise
    if latest is None:
        raise ValueError(f"ChirpStack retained no post-assignment uplink for {target.name}")
    return latest


def _matching_row(
    rows: dict[str, list[dict[str, Any]]],
    *,
    key: str,
    timestamp_ms: int,
) -> dict[str, Any] | None:
    """Return the telemetry row at one exact ThingsBoard observation timestamp."""

    return next((row for row in rows.get(key, []) if row.get("ts") == timestamp_ms), None)


def correlate_uplink(
    *,
    target: MilesightTarget,
    event: dict[str, Any],
    rows: dict[str, list[dict[str, Any]]],
    pilot_profile_id: str,
    not_before: datetime,
) -> dict[str, Any]:
    """Correlate one DR2 ChirpStack event with its exact ThingsBoard RF record.

    Args:
        target: Expected Milesight device identity.
        event: Retained ChirpStack uplink event.
        rows: ThingsBoard RF telemetry grouped by key.
        pilot_profile_id: Expected isolated DR2 profile identifier.
        not_before: Inclusive assignment boundary.

    Returns:
        Correlation checks, matched RF evidence, and the evaluation boundary.

    Raises:
        ValueError: If a candidate frame-counter value or timestamp is malformed.
    """

    frame_counter = event.get("fCnt")
    counter_row = next(
        (
            row
            for row in rows.get("f_cnt", [])
            if isinstance(row.get("value"), (int, float, str))
            and int(row["value"]) == frame_counter
        ),
        None,
    )
    timestamp_ms = counter_row.get("ts") if isinstance(counter_row, dict) else None
    if not isinstance(timestamp_ms, int):
        timestamp_ms = -1
    dr_row = _matching_row(rows, key="dr", timestamp_ms=timestamp_ms)
    rssi_row = _matching_row(rows, key="rssi", timestamp_ms=timestamp_ms)
    snr_row = _matching_row(rows, key="snr", timestamp_ms=timestamp_ms)
    event_time = event.get("time")
    event_ms = (
        int(parse_timestamp(event_time).timestamp() * 1_000)
        if isinstance(event_time, str)
        else -1
    )
    device_info = event.get("deviceInfo")
    if not isinstance(device_info, dict):
        device_info = {}
    rx_info = event.get("rxInfo")
    receiver = rx_info[0] if isinstance(rx_info, list) and rx_info else {}
    if not isinstance(receiver, dict):
        receiver = {}
    checks = {
        "chirpstack_identity_matches": (
            device_info.get("deviceName") == target.name
            and device_info.get("devEui") == target.dev_eui
        ),
        "pilot_profile_matches": device_info.get("deviceProfileId") == pilot_profile_id,
        "uplink_after_assignment": (
            isinstance(event_time, str) and parse_timestamp(event_time) >= not_before
        ),
        "chirpstack_dr2": event.get("dr") == 2,
        "thingsboard_frame_counter_matches": counter_row is not None,
        "thingsboard_dr2": dr_row is not None and int(dr_row.get("value", -1)) == 2,
        "thingsboard_delivery_correlates": 0
        <= timestamp_ms - event_ms
        <= MAX_THINGSBOARD_LAG_MS,
    }
    confirmed = all(checks.values())
    thingsboard_time = _iso_from_ms(timestamp_ms) if timestamp_ms >= 0 else None
    return {
        "device": {"name": target.name, "dev_eui": target.dev_eui},
        "confirmed": confirmed,
        "checks": checks,
        "dr2_uplink": {
            "chirpstack_time": event_time,
            "thingsboard_time": thingsboard_time,
            "f_cnt": frame_counter,
            "dr": event.get("dr"),
            "rssi": receiver.get("rssi"),
            "snr": receiver.get("snr"),
            "gateway_id": receiver.get("gatewayId"),
        },
        "thingsboard": {
            "f_cnt": counter_row,
            "dr": dr_row,
            "rssi": rssi_row,
            "snr": snr_row,
            "maximum_accepted_delivery_lag_ms": MAX_THINGSBOARD_LAG_MS,
        },
        "evaluation_window": {
            "start": thingsboard_time,
            "evaluate_after": (
                _iso_from_ms(timestamp_ms + int(timedelta(hours=24).total_seconds() * 1_000))
                if timestamp_ms >= 0
                else None
            ),
        },
    }


__all__ = ["RF_KEYS", "correlate_uplink", "latest_uplink_after", "parse_timestamp"]
