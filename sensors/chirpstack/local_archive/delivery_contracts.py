"""Define archive delivery models and pure PostgreSQL row normalization."""

from __future__ import annotations

import base64
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from common.values.time_helpers import format_aware_rfc3339


@dataclass(frozen=True)
class ReplayItem:
    """Represent one leased uplink and its preferred exact MQTT envelope.

    Attributes:
        deduplication_id: Stable ChirpStack event identity.
        sink: External delivery destination.
        attempt_id: Immutable delivery-attempt row identity.
        attempt_count: One-based delivery attempt count.
        event_time: Source event timestamp.
        event_time_ns: Source timestamp at nanosecond precision.
        tenant_id: Source ChirpStack tenant identity.
        tenant_name: Source ChirpStack tenant name.
        application_id: Source ChirpStack application identity.
        application_name: Source ChirpStack application name.
        device_profile_id: Source ChirpStack device-profile identity.
        device_profile_name: Source ChirpStack device-profile name.
        device_name: Source ChirpStack device name.
        dev_eui: Lowercase hexadecimal device EUI.
        tags: Source device tags.
        dev_addr: LoRaWAN device address.
        adr: Whether adaptive data rate was active.
        dr: LoRaWAN data-rate index.
        f_cnt: LoRaWAN frame counter.
        f_port: LoRaWAN frame port.
        confirmed: Whether the uplink was confirmed.
        data: Decoded uplink bytes.
        object: Decoded ChirpStack object payload.
        rx_info: Gateway receive metadata.
        tx_info: Uplink transmission metadata.
        exact_payload: Original MQTT envelope when archived locally.
    """

    deduplication_id: UUID
    sink: str
    attempt_id: int
    attempt_count: int
    event_time: datetime
    event_time_ns: int
    tenant_id: UUID
    tenant_name: str
    application_id: UUID
    application_name: str
    device_profile_id: UUID
    device_profile_name: str
    device_name: str
    dev_eui: str
    tags: Mapping[str, str]
    dev_addr: str
    adr: bool
    dr: int
    f_cnt: int
    f_port: int
    confirmed: bool
    data: bytes
    object: Mapping[str, Any]
    rx_info: tuple[Mapping[str, Any], ...]
    tx_info: Mapping[str, Any]
    exact_payload: Mapping[str, Any] | None

    def event_payload(self) -> dict[str, Any]:
        """Return the exact MQTT envelope or reconstruct its stable equivalent.

        Returns:
            Mutable JSON object suitable for replay to external sinks.
        """

        if self.exact_payload is not None:
            return dict(self.exact_payload)
        timestamp = format_aware_rfc3339(self.event_time.astimezone(timezone.utc))
        return {
            "deduplicationId": str(self.deduplication_id),
            "time": timestamp,
            "deviceInfo": {
                "tenantId": str(self.tenant_id),
                "tenantName": self.tenant_name,
                "applicationId": str(self.application_id),
                "applicationName": self.application_name,
                "deviceProfileId": str(self.device_profile_id),
                "deviceProfileName": self.device_profile_name,
                "deviceName": self.device_name,
                "devEui": self.dev_eui,
                "tags": dict(self.tags),
            },
            "devAddr": self.dev_addr,
            "adr": self.adr,
            "dr": self.dr,
            "fCnt": self.f_cnt,
            "fPort": self.f_port,
            "confirmed": self.confirmed,
            "data": base64.b64encode(self.data).decode("ascii"),
            "object": dict(self.object),
            "rxInfo": [dict(item) for item in self.rx_info],
            "txInfo": dict(self.tx_info),
        }


@dataclass(frozen=True)
class DeviceIntegrations:
    """Hold read-only ChirpStack device variables and sink configurations.

    Attributes:
        variables: Device variables used by sink adapters.
        configurations: Application integration configuration keyed by sink kind.
    """

    variables: Mapping[str, str]
    configurations: Mapping[str, Mapping[str, Any]]


def replay_item_from_row(
    row: Sequence[Any],
    *,
    attempt_id: int,
    attempt_count: int,
) -> ReplayItem:
    """Normalize one ordered delivery query row into a replay contract.

    Args:
        row: Ordered repository delivery-query values.
        attempt_id: Immutable delivery-attempt row identity.
        attempt_count: One-based delivery attempt count.

    Returns:
        Typed replay item with an exact or timestamp-faithful payload.
    """

    event_time = row[3]
    exact_time_ns = row[23]
    event_time_ns = (
        int(exact_time_ns)
        if exact_time_ns is not None
        else (int(event_time.timestamp()) * 1_000_000_000 + event_time.microsecond * 1_000)
    )
    return ReplayItem(
        deduplication_id=row[0],
        sink=str(row[1]),
        attempt_id=attempt_id,
        attempt_count=attempt_count,
        event_time=event_time,
        event_time_ns=event_time_ns,
        tenant_id=row[4],
        tenant_name=str(row[5]),
        application_id=row[6],
        application_name=str(row[7]),
        device_profile_id=row[8],
        device_profile_name=str(row[9]),
        device_name=str(row[10]),
        dev_eui=str(row[11]),
        tags=dict(row[12]),
        dev_addr=str(row[13]),
        adr=bool(row[14]),
        dr=int(row[15]),
        f_cnt=int(row[16]),
        f_port=int(row[17]),
        confirmed=bool(row[18]),
        data=bytes(row[19]),
        object=dict(row[20]),
        rx_info=tuple(dict(value) for value in row[21]),
        tx_info=dict(row[22]),
        exact_payload=dict(row[24]) if row[24] is not None else None,
    )


def integration_snapshots_from_rows(
    rows: Iterable[Sequence[Any]],
) -> dict[str, tuple[Any, dict[str, str], dict[str, Mapping[str, Any]]]]:
    """Group core database integration rows into per-device snapshots.

    Args:
        rows: Ordered device/application/integration query rows.

    Returns:
        Application identity, device variables, and configurations keyed by DevEUI.
    """

    snapshots: dict[
        str,
        tuple[Any, dict[str, str], dict[str, Mapping[str, Any]]],
    ] = {}
    for row_dev_eui, application_id, variables, kind, configuration in rows:
        key = str(row_dev_eui).lower()
        if key not in snapshots:
            snapshots[key] = (
                application_id,
                {str(name): str(value) for name, value in dict(variables).items()},
                {},
            )
        if kind is not None:
            snapshots[key][2][str(kind)] = _unwrap_configuration(configuration)
    return snapshots


def device_integrations_from_row(row: Sequence[Any]) -> DeviceIntegrations:
    """Normalize one archived sink-configuration row.

    Args:
        row: Variables and configurations from the archive database.

    Returns:
        Read-only device integration contract.
    """

    return DeviceIntegrations(
        {str(key): str(value) for key, value in dict(row[0]).items()},
        {
            str(kind): _unwrap_configuration(configuration)
            for kind, configuration in dict(row[1]).items()
        },
    )


def _unwrap_configuration(value: object) -> Mapping[str, Any]:
    """Read an integration configuration, unwrapping a single-key envelope.

    ChirpStack returns some integration configurations wrapped in one outer key naming
    the integration kind, so a lone nested object is unwrapped.

    Args:
        value: Decoded integration configuration.

    Returns:
        The configuration fields themselves.

    Raises:
        ValueError: If the configuration is not a JSON object.
    """

    if not isinstance(value, Mapping):
        raise ValueError("ChirpStack integration configuration must be a JSON object")
    if len(value) == 1:
        nested = next(iter(value.values()))
        if isinstance(nested, Mapping):
            return dict(nested)
    return dict(value)


__all__ = [
    "DeviceIntegrations",
    "ReplayItem",
    "device_integrations_from_row",
    "integration_snapshots_from_rows",
    "replay_item_from_row",
]
