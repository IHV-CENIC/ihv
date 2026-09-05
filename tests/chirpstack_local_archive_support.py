"""Shared ChirpStack local-archive fixtures for the per-module archive test files.

One canonical uplink event backs every archive contract, MQTT dispatch, replay, installation,
and cutover assertion, so the exact-payload and nanosecond-identity expectations stay in step
across the split test files.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping
from uuid import UUID

from dashboard.chirpstack.local_archive.delivery_contracts import ReplayItem


REPO_ROOT = Path(__file__).resolve().parents[1]
EVENT_ID = UUID("30270303-19fc-49fc-99a0-0d0d09374a1c")
APPLICATION_ID = UUID("a511c18f-3f42-448d-894e-ebd34ded80de")


def event_payload() -> dict[str, Any]:
    """Return the canonical decoded ChirpStack uplink event used across archive tests."""

    return {
        "deduplicationId": str(EVENT_ID),
        "time": "2026-08-20T06:01:02.123456789Z",
        "deviceInfo": {
            "tenantId": "7161e400-2e8f-4b5f-9b04-9481f09ddcbb",
            "tenantName": "IHV",
            "applicationId": str(APPLICATION_ID),
            "applicationName": "SDI-12-LS",
            "deviceProfileId": "c5618790-7705-475f-a5ea-5e87816e90ee",
            "deviceProfileName": "SDI-12",
            "deviceName": "SDI-12-LS-US915-1",
            "devEui": "A8404111F05C5EF9",
            "tags": {"block": "Block 1"},
        },
        "devAddr": "01a2b3c4",
        "adr": True,
        "dr": 3,
        "fCnt": 9921,
        "fPort": 2,
        "confirmed": False,
        "data": "AQID",
        "object": {
            "BatV": 3.42,
            "flags": [True, "ok"],
            "location": {"latitude": 38.5, "longitude": -122.9},
        },
        "rxInfo": [{"rssi": -91, "snr": 8.5}, {"rssi": -96, "snr": 9.0}],
        "txInfo": {"frequency": 902500000},
    }


def replay_item() -> ReplayItem:
    """Return the replay item that corresponds to :func:`event_payload`."""

    payload = event_payload()
    info = payload["deviceInfo"]
    return ReplayItem(
        deduplication_id=EVENT_ID,
        sink="influxdb",
        attempt_id=7,
        attempt_count=1,
        event_time=datetime(2026, 8, 20, 6, 1, 2, 123456, tzinfo=timezone.utc),
        event_time_ns=1_787_205_662_123_456_789,
        tenant_id=UUID(info["tenantId"]),
        tenant_name=info["tenantName"],
        application_id=APPLICATION_ID,
        application_name=info["applicationName"],
        device_profile_id=UUID(info["deviceProfileId"]),
        device_profile_name=info["deviceProfileName"],
        device_name=info["deviceName"],
        dev_eui=info["devEui"].lower(),
        tags=info["tags"],
        dev_addr=payload["devAddr"],
        adr=payload["adr"],
        dr=payload["dr"],
        f_cnt=payload["fCnt"],
        f_port=payload["fPort"],
        confirmed=payload["confirmed"],
        data=b"\x01\x02\x03",
        object=payload["object"],
        rx_info=tuple(payload["rxInfo"]),
        tx_info=payload["txInfo"],
        exact_payload=payload,
    )


def delivery_row(
    *,
    exact_payload: Mapping[str, Any] | None,
    exact_time_ns: int | None,
) -> tuple[Any, ...]:
    """Return one delivery-ledger row for :func:`replay_item` with chosen exact columns."""

    item = replay_item()
    return (
        item.deduplication_id,
        item.sink,
        0,
        item.event_time,
        item.tenant_id,
        item.tenant_name,
        item.application_id,
        item.application_name,
        item.device_profile_id,
        item.device_profile_name,
        item.device_name,
        item.dev_eui,
        item.tags,
        item.dev_addr,
        item.adr,
        item.dr,
        item.f_cnt,
        item.f_port,
        item.confirmed,
        item.data,
        item.object,
        item.rx_info,
        item.tx_info,
        exact_time_ns,
        exact_payload,
    )


__all__ = [
    "APPLICATION_ID",
    "EVENT_ID",
    "REPO_ROOT",
    "delivery_row",
    "event_payload",
    "replay_item",
]
