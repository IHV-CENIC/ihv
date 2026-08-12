"""Collect ThingsBoard delivery evidence for the canonical EM300-DI device."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from dashboard.chirpstack.em300_di_audit_contract import DEVICE_NAME, UPLINK_KEYS
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession,
    session_request,
)
from dashboard.thingsboard.thingsboard_device_queries import (
    device_id,
    fetch_device_infos,
)
from dashboard.thingsboard.thingsboard_telemetry_snapshot_reads import fetch_timeseries_keys
from dashboard.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows


def _iso_from_ms(value: int) -> str:
    """Render a Unix-millisecond timestamp as RFC 3339 UTC text.

    Args:
        value: Unix timestamp in milliseconds.

    Returns:
        Millisecond-precision UTC timestamp text.
    """

    return (
        datetime.fromtimestamp(value / 1000, tz=timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _latest_payload(
    session: ThingsBoardSession, current_device_id: str, keys: list[str]
) -> dict[str, Any]:
    """Read one latest ThingsBoard value per telemetry key.

    Args:
        session: Authenticated ThingsBoard session.
        current_device_id: Canonical ThingsBoard device identifier.
        keys: Telemetry keys to request.

    Returns:
        Raw latest-timeseries payload keyed by telemetry name.

    Raises:
        ValueError: If ThingsBoard does not return an object.
    """

    query = urlencode({"keys": ",".join(keys), "useStrictDataTypes": "true"})
    payload = session_request(
        session,
        path=(f"/api/plugins/telemetry/DEVICE/{current_device_id}/values/timeseries?{query}"),
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard latest telemetry response is not an object")
    return payload


def _latest_rows(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Normalize a latest-timeseries response to one timestamped row per key.

    Args:
        payload: Raw ThingsBoard latest-timeseries response.

    Returns:
        Valid single-row entries keyed by telemetry name.
    """

    normalized: dict[str, dict[str, Any]] = {}
    for key, rows in payload.items():
        if not isinstance(key, str) or not isinstance(rows, list) or len(rows) != 1:
            continue
        row = rows[0]
        if isinstance(row, dict) and isinstance(row.get("ts"), int):
            normalized[key] = row
    return normalized


def _application_id(session: ThingsBoardSession, current_device_id: str) -> str:
    """Return the ChirpStack application ID retained on the ThingsBoard device."""

    payload = session_request(
        session,
        path=f"/api/plugins/telemetry/DEVICE/{current_device_id}/values/attributes",
        method="GET",
    )
    if not isinstance(payload, list):
        raise ValueError("EM300-DI attributes response is not a list")
    matches = [
        item.get("value")
        for item in payload
        if isinstance(item, dict) and item.get("key") == "application_id"
    ]
    if len(matches) != 1 or not isinstance(matches[0], str) or not matches[0]:
        raise ValueError("EM300-DI has no unique ThingsBoard application_id attribute")
    return matches[0]


def collect_thingsboard(
    config_path: Path,
    *,
    chirpstack_last_seen_ms: int,
    recorded_at_ms: int,
) -> dict[str, Any]:
    """Collect latest telemetry and the post-ChirpStack evidence window.

    Args:
        config_path: ThingsBoard credential configuration file.
        chirpstack_last_seen_ms: Migrated ChirpStack last-seen timestamp in milliseconds.
        recorded_at_ms: Audit-window end timestamp in milliseconds.

    Returns:
        JSON-compatible latest telemetry and frame-counter evidence.

    Raises:
        ValueError: If the target is ambiguous, telemetry is incomplete, or the bounded
            history query reaches its safety limit.
    """

    session = load_authenticated_session(config_path)
    matches = [
        item
        for item in fetch_device_infos(session, page_size=100)
        if item.get("name") == DEVICE_NAME
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one ThingsBoard EM300-DI, found {len(matches)}")
    info = matches[0]
    current_device_id = device_id(info)
    if current_device_id is None:
        raise ValueError("ThingsBoard EM300-DI has no device ID")
    keys = fetch_timeseries_keys(session, device_id=current_device_id)
    latest = _latest_rows(_latest_payload(session, current_device_id, keys))
    missing_uplink_keys = sorted(set(UPLINK_KEYS) - set(latest))
    if missing_uplink_keys:
        raise ValueError(f"EM300-DI is missing latest keys: {', '.join(missing_uplink_keys)}")
    uplink_timestamps = {latest[key]["ts"] for key in UPLINK_KEYS}
    if len(uplink_timestamps) != 1:
        raise ValueError("EM300-DI latest uplink keys do not share one timestamp")
    latest_uplink_ms = uplink_timestamps.pop()
    later_rows = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=("f_cnt",),
        start_ts=chirpstack_last_seen_ms + 1,
        end_ts=recorded_at_ms,
        limit=100_000,
    ).get("f_cnt", [])
    if len(later_rows) == 100_000:
        raise ValueError("Post-ChirpStack ThingsBoard query reached its safety limit")
    return {
        "name": DEVICE_NAME,
        "application_id": _application_id(session, current_device_id),
        "active": info.get("active"),
        "telemetry_keys": keys,
        "latest_uplink_at": _iso_from_ms(latest_uplink_ms),
        "latest_uplink": {key: latest[key].get("value") for key in UPLINK_KEYS},
        "post_chirpstack_last_seen_frame_counter_rows": {
            "count": len(later_rows),
            "first_at": _iso_from_ms(later_rows[0]["ts"]) if later_rows else None,
            "last_at": _iso_from_ms(later_rows[-1]["ts"]) if later_rows else None,
        },
    }


__all__ = ["collect_thingsboard"]
