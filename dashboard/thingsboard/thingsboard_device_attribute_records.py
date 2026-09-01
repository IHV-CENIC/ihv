"""Project live ThingsBoard devices into normalized attribute records for GIS consumers."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, TypedDict

from dashboard.thingsboard.thingsboard_entities import entity_id_from_item
from dashboard.thingsboard.thingsboard_device_queries import (
    device_name,
    fetch_device_attributes,
    load_device_snapshot,
)
from scripts.text_values import collapsed_text as _collapsed_text


class DeviceAttributeRecord(TypedDict):
    """Represent one live device and its requested server-scope attributes.

    Attributes:
        device_id: ThingsBoard device identifier.
        device_name: Normalized display name selected from attributes or device info.
        attributes: Requested server-scope attribute values keyed by attribute name.
    """

    device_id: str
    device_name: str
    attributes: dict[str, Any]


def load_device_attribute_records(
    config_path: Path,
    page_size: int,
    *,
    attribute_keys: Sequence[str],
) -> list[DeviceAttributeRecord]:
    """Load live devices with caller-selected server-scope attributes.

    Attribute-provided ``device_name`` values take precedence over the device-info name so
    GIS consumers use one normalized identity.

    Args:
        config_path: Path to the ThingsBoard credentials configuration.
        page_size: Number of device records requested from each page.
        attribute_keys: Server-scope attribute names to retrieve for every device.

    Returns:
        Attribute records for device-info rows with usable identifiers and names.
    """

    snapshot = load_device_snapshot(config_path, page_size)
    records: list[DeviceAttributeRecord] = []
    for info in snapshot.device_infos:
        current_device_id = entity_id_from_item(info)
        if not current_device_id:
            continue
        attributes = fetch_device_attributes(
            snapshot.session,
            current_device_id=current_device_id,
            keys=attribute_keys,
        )
        current_name = _collapsed_text(attributes.get("device_name")) or _collapsed_text(
            device_name(info)
        )
        if current_name:
            records.append(
                {
                    "device_id": current_device_id,
                    "device_name": current_name,
                    "attributes": attributes,
                }
            )
    return records


__all__ = ["DeviceAttributeRecord", "load_device_attribute_records"]
