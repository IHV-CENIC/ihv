"""Project sensor events and reconcile live/historical uplink identities."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Iterable, Mapping, Sequence
from uuid import UUID, uuid5

from map.sensor_ingestion.contracts import SensorUplink
from scripts.json_helpers import mapping_or_empty as _mapping
from scripts.time_helpers import format_aware_rfc3339, parse_rfc3339_ns


_EVENT_NAMESPACE = UUID("53e223dd-67d2-474d-9de6-77492226b64f")
_HISTORICAL_LIVE_MATCH_TOLERANCE_NS = 5_000_000_000


@dataclass(frozen=True)
class EventProjection:
    """Persistence fields derived from one non-uplink ChirpStack event."""

    event_id: UUID
    observed_at: datetime | None
    observed_at_ns: int | None
    dev_eui: str | None
    device_name: str | None
    application_name: str | None


def project_event(event_type: str, payload: Mapping[str, Any]) -> EventProjection:
    """Return the stable identity and searchable fields for a raw event."""

    deduplication_id = payload.get("deduplicationId")
    observed_at = None
    observed_at_ns = None
    if isinstance(payload.get("time"), str):
        observed_at, observed_at_ns = parse_rfc3339_ns(payload["time"])
    device_info = _mapping(payload.get("deviceInfo"))
    if isinstance(deduplication_id, str) and deduplication_id:
        event_id = UUID(deduplication_id)
    else:
        identity = ":".join(
            (
                event_type,
                str(device_info.get("devEui", "")),
                str(observed_at_ns or ""),
                str(payload.get("queueItemId", payload.get("downlinkId", ""))),
            )
        )
        event_id = uuid5(_EVENT_NAMESPACE, identity)
    return EventProjection(
        event_id=event_id,
        observed_at=observed_at,
        observed_at_ns=observed_at_ns,
        dev_eui=_optional_text(device_info.get("devEui")),
        device_name=_optional_text(device_info.get("deviceName")),
        application_name=_optional_text(device_info.get("applicationName")),
    )


def historical_event_payload(uplink: SensorUplink) -> dict[str, Any]:
    """Project a replayed uplink into the raw-event payload contract."""

    return {
        "time": format_aware_rfc3339(uplink.observed_at),
        "deviceInfo": {
            "applicationName": uplink.application_name,
            "deviceName": uplink.device_name,
            "devEui": uplink.dev_eui,
        },
        "fCnt": uplink.f_cnt,
        "fPort": uplink.f_port,
        "object": dict(uplink.object),
        "historical": True,
    }


def uplink_identity_window(
    uplinks: Sequence[SensorUplink],
) -> tuple[list[str], int, int]:
    """Return device and nanosecond bounds for an existing-identity query."""

    observed_at_ns = [uplink.observed_at_ns for uplink in uplinks]
    return (
        sorted({uplink.dev_eui for uplink in uplinks}),
        min(observed_at_ns) - _HISTORICAL_LIVE_MATCH_TOLERANCE_NS,
        max(observed_at_ns) + _HISTORICAL_LIVE_MATCH_TOLERANCE_NS,
    )


def reconcile_uplink_identities(
    uplinks: Sequence[SensorUplink],
    stored_rows: Iterable[tuple[str, int, int | None, UUID]],
) -> list[SensorUplink]:
    """Reuse stored IDs for exact or unambiguous historical/live matches."""

    rows = list(stored_rows)
    exact = {
        (dev_eui.strip(), timestamp_ns): deduplication_id
        for dev_eui, timestamp_ns, _f_cnt, deduplication_id in rows
    }
    by_frame_counter: dict[tuple[str, int], list[tuple[int, UUID]]] = {}
    for dev_eui, timestamp_ns, f_cnt, deduplication_id in rows:
        if f_cnt is not None:
            by_frame_counter.setdefault((dev_eui.strip(), f_cnt), []).append(
                (timestamp_ns, deduplication_id)
            )

    def existing_id(uplink: SensorUplink) -> UUID:
        """Find the stored identity one uplink should reuse.

        An exact device and timestamp match always wins. A historical uplink can also
        reuse a live row through its frame counter, but only when exactly one stored row
        is close enough in time, because two candidates cannot be told apart.
        """

        exact_id = exact.get((uplink.dev_eui, uplink.observed_at_ns))
        if exact_id is not None:
            return exact_id
        if uplink.f_cnt is None or "influxdb" not in uplink.sources:
            return uplink.deduplication_id
        candidates = [
            deduplication_id
            for timestamp_ns, deduplication_id in by_frame_counter.get(
                (uplink.dev_eui, uplink.f_cnt), []
            )
            if abs(timestamp_ns - uplink.observed_at_ns) <= _HISTORICAL_LIVE_MATCH_TOLERANCE_NS
        ]
        return candidates[0] if len(candidates) == 1 else uplink.deduplication_id

    return [replace(uplink, deduplication_id=existing_id(uplink)) for uplink in uplinks]


def _optional_text(value: object) -> str | None:
    """Read optional text, treating an empty string and any other type as absent."""

    return value if isinstance(value, str) and value else None


__all__ = [
    "EventProjection",
    "historical_event_payload",
    "project_event",
    "reconcile_uplink_identities",
    "uplink_identity_window",
]
