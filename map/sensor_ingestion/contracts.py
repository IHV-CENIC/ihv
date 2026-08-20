"""Normalize live and historical ChirpStack uplinks for Postgres persistence."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import Any, Mapping
from uuid import UUID, uuid5


_HISTORICAL_NAMESPACE = UUID("887ad433-b4da-43ae-b115-34c3bf1fd673")
_RFC3339_PATTERN = re.compile(
    r"^(?P<prefix>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})"
    r"(?:\.(?P<fraction>\d{1,9}))?(?P<zone>Z|[+-]\d{2}:\d{2})$"
)
_DEV_EUI_PATTERN = re.compile(r"^[0-9a-f]{16}$")


@dataclass(frozen=True)
class SensorUplink:
    """Canonical sensor uplink shared by live ingestion and historical backfill."""

    deduplication_id: UUID
    observed_at: datetime
    observed_at_ns: int
    tenant_id: UUID | None
    tenant_name: str | None
    application_id: UUID | None
    application_name: str
    device_profile_id: UUID | None
    device_profile_name: str | None
    device_name: str
    dev_eui: str
    tags: Mapping[str, str]
    dev_addr: str | None
    adr: bool | None
    dr: int | None
    f_cnt: int | None
    f_port: int | None
    confirmed: bool | None
    data: bytes | None
    object: Mapping[str, Any]
    rx_info: tuple[Mapping[str, Any], ...]
    tx_info: Mapping[str, Any]
    raw_event: Mapping[str, Any] | None
    sources: tuple[str, ...]


def parse_rfc3339_ns(value: str) -> tuple[datetime, int]:
    """Parse an RFC 3339 timestamp while retaining its nanosecond identity."""

    match = _RFC3339_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError(f"invalid RFC 3339 timestamp: {value!r}")
    fraction = (match.group("fraction") or "").ljust(9, "0")
    zone = match.group("zone")
    zone_text = "+00:00" if zone == "Z" else zone
    parsed = datetime.fromisoformat(f"{match.group('prefix')}.{fraction[:6]}{zone_text}")
    utc = parsed.astimezone(timezone.utc)
    seconds = int(utc.timestamp())
    return utc, seconds * 1_000_000_000 + int(fraction)


def historical_deduplication_id(dev_eui: str, observed_at_ns: int) -> UUID:
    """Return the stable synthetic identity used by replayable history imports."""

    return uuid5(_HISTORICAL_NAMESPACE, f"{dev_eui}:{observed_at_ns}")


def uplink_from_http_event(payload: Mapping[str, Any]) -> SensorUplink:
    """Validate and normalize one ChirpStack JSON ``up`` event."""

    device_info = _mapping(payload.get("deviceInfo"), "deviceInfo")
    dev_eui = _dev_eui(device_info.get("devEui"))
    observed_at, observed_at_ns = parse_rfc3339_ns(_text(payload.get("time"), "time"))
    deduplication_id = UUID(_text(payload.get("deduplicationId"), "deduplicationId"))
    encoded_data = payload.get("data")
    data = None
    if encoded_data not in (None, ""):
        try:
            data = base64.b64decode(_text(encoded_data, "data"), validate=True)
        except ValueError as exc:
            raise ValueError("data must be canonical base64") from exc
    rx_info_value = payload.get("rxInfo", [])
    if not isinstance(rx_info_value, list) or not all(
        isinstance(item, Mapping) for item in rx_info_value
    ):
        raise ValueError("rxInfo must be a list of objects")
    return SensorUplink(
        deduplication_id=deduplication_id,
        observed_at=observed_at,
        observed_at_ns=observed_at_ns,
        tenant_id=_optional_uuid(device_info.get("tenantId"), "tenantId"),
        tenant_name=_optional_text(device_info.get("tenantName")),
        application_id=_optional_uuid(device_info.get("applicationId"), "applicationId"),
        application_name=_text(device_info.get("applicationName"), "applicationName"),
        device_profile_id=_optional_uuid(
            device_info.get("deviceProfileId"),
            "deviceProfileId",
        ),
        device_profile_name=_optional_text(device_info.get("deviceProfileName")),
        device_name=_text(device_info.get("deviceName"), "deviceName"),
        dev_eui=dev_eui,
        tags=_string_mapping(device_info.get("tags", {}), "tags"),
        dev_addr=_optional_hex(payload.get("devAddr"), 8, "devAddr"),
        adr=_optional_bool(payload.get("adr"), "adr"),
        dr=_optional_int(payload.get("dr"), "dr", minimum=0),
        f_cnt=_optional_int(payload.get("fCnt"), "fCnt", minimum=0),
        f_port=_optional_int(payload.get("fPort"), "fPort", minimum=0, maximum=255),
        confirmed=_optional_bool(payload.get("confirmed"), "confirmed"),
        data=data,
        object=_mapping(payload.get("object", {}), "object"),
        rx_info=tuple(dict(item) for item in rx_info_value),
        tx_info=_mapping(payload.get("txInfo", {}), "txInfo"),
        raw_event=dict(payload),
        sources=("chirpstack_http",),
    )


def _mapping(value: object, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{name} must be an object")
    return value


def _string_mapping(value: object, name: str) -> Mapping[str, str]:
    record = _mapping(value, name)
    if not all(isinstance(key, str) and isinstance(item, str) for key, item in record.items()):
        raise ValueError(f"{name} must contain only string keys and values")
    return {str(key): str(item) for key, item in record.items()}


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _optional_text(value: object) -> str | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise ValueError("optional text value must be a string")
    return value


def _optional_uuid(value: object, name: str) -> UUID | None:
    if value in (None, ""):
        return None
    try:
        return UUID(_text(value, name))
    except ValueError as exc:
        raise ValueError(f"{name} must be a UUID") from exc


def _dev_eui(value: object) -> str:
    normalized = _text(value, "devEui").lower()
    if _DEV_EUI_PATTERN.fullmatch(normalized) is None:
        raise ValueError("devEui must contain exactly 16 hexadecimal characters")
    return normalized


def _optional_hex(value: object, length: int, name: str) -> str | None:
    if value in (None, ""):
        return None
    normalized = _text(value, name).lower()
    if re.fullmatch(rf"[0-9a-f]{{{length}}}", normalized) is None:
        raise ValueError(f"{name} must contain exactly {length} hexadecimal characters")
    return normalized


def _optional_int(
    value: object,
    name: str,
    *,
    minimum: int,
    maximum: int | None = None,
) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f"{name} is outside its supported range")
    return value


def _optional_bool(value: object, name: str) -> bool | None:
    if value is None:
        return None
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a boolean")
    return value


__all__ = [
    "SensorUplink",
    "historical_deduplication_id",
    "parse_rfc3339_ns",
    "uplink_from_http_event",
]
