"""Placemark normalization helpers for the KMZ normalization script."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

from GIS.scripts.se0x_names import normalize_kmz_name, se0x_parent_name
from scripts.text_values import collapsed_text as _collapsed_text

from GIS.kmz.kml_text_helpers import clean_kml_text, is_photo_description
from GIS.kmz.kml_tree_mutations import (
    set_child_text,
    set_placemark_name,
)
from GIS.kmz.kml_tree_queries import (
    child_text,
    has_multi_geometry,
    has_point_geometry,
    iter_kml_children,
    iter_kml_descendants,
    iter_placemarks,
    placemark_style_url,
    visible_name,
)
from GIS.kmz.kmz_sensor_description import description_fields, render_description

DEVICE_NAME_RE = re.compile(
    r"^(?:APOGEE|EM\d+|RAK\d+|RS485|SDI-12|SE0[1X]|SENSECAP|WT\d+)",
    re.IGNORECASE,
)
BAD_NS_LINK_RE = re.compile(
    r"<ns\d+:link\b[^>]*/>|<ns\d+:link\b[^>]*>.*?</ns\d+:link>",
    re.DOTALL | re.IGNORECASE,
)
REFERENCE_NAMES = {"SE0X-LS-2 SOIL 1", "SE0X-LS-2 SENSOR 1"}


def normalize_name(name: str) -> tuple[str | None, str]:
    """Normalize a placemark name and return its parent SE0X device when relevant."""
    normalized = normalize_kmz_name(name)
    return se0x_parent_name(normalized), normalized


def normalize_container_name(name: str | None) -> str:
    """Drop a trailing ``.kml`` suffix from a visible container name."""
    cleaned = _collapsed_text(name)
    if cleaned.lower().endswith(".kml"):
        return cleaned[:-4]
    return cleaned


def sanitize_kml_payload(kml_payload: bytes) -> bytes:
    """Strip invalid namespaced link elements that break XML parsing."""
    text = kml_payload.decode("utf-8", errors="ignore")
    cleaned = BAD_NS_LINK_RE.sub("", text)
    return cleaned.encode("utf-8")


def is_photo_style(style: str) -> bool:
    """Return whether a KML style token points at a photo-style marker."""
    normalized = _collapsed_text(style).lower()
    return "photoicon" in normalized or "__image" in normalized


def is_block_label_style(style: str) -> bool:
    """Return whether a placemark uses the block-label anchor style."""
    return _collapsed_text(style).startswith("#BlockLabelStyle")


def formatted_description(
    normalized_name: str,
    raw_description: str,
    *,
    sensor_rows: dict[str, dict[str, str]],
) -> str:
    """Render the normalized placemark description for one device name."""
    sensor_row = sensor_rows.get(normalized_name.upper())
    return render_description(
        description_fields(
            name=normalized_name,
            raw_description=raw_description,
            sensor_row=sensor_row,
        )
    )


def record_device_presence(
    device_name: str | None,
    normalized_name: str,
    *,
    sensor_devices: set[str],
    parent_devices: set[str],
) -> None:
    """Track whether a normalized device placemark is a parent or sensor child."""
    if device_name is None:
        return
    if "Sensor" in normalized_name:
        sensor_devices.add(device_name)
    else:
        parent_devices.add(device_name)


def build_normalization_summary(
    *,
    reference_style: str,
    renamed_count: int,
    styled_count: int,
    description_count: int,
    sensor_devices: set[str],
    parent_devices: set[str],
) -> dict[str, Any]:
    """Build the shared normalization summary payload for KMZ device updates."""
    return {
        "reference_style": reference_style,
        "renamed_count": renamed_count,
        "styled_count": styled_count,
        "description_count": description_count,
        "parent_present": sorted(parent_devices),
        "parent_missing": sorted(sensor_devices - parent_devices),
    }


def find_reference_style(root: ET.Element) -> str:
    """Find the reference SE0X style URL in the parsed KML tree."""
    for placemark in iter_placemarks(root):
        style = placemark_style_url(placemark)
        if visible_name(placemark).upper() in REFERENCE_NAMES and style:
            return style
    raise ValueError("Could not find reference SE0X-LS-2 Sensor 1 / SOIL 1 styleUrl")


def is_photo_placemark(placemark: ET.Element) -> bool:
    """Return whether a parsed placemark is a photo marker rather than a device."""
    name = visible_name(placemark).upper()
    style = placemark_style_url(placemark)
    raw_description = child_text(placemark, "description")
    return (
        name.startswith("PHOTO ")
        or is_photo_style(style)
        or is_photo_description(raw_description)
    )


def is_style_target_placemark(placemark: ET.Element) -> bool:
    """Return whether a parsed placemark should inherit the purple cross style."""
    if not has_point_geometry(placemark):
        return False
    if has_multi_geometry(placemark):
        return False
    if is_block_label_style(placemark_style_url(placemark)):
        return False
    return not is_photo_placemark(placemark)


def is_device_point_placemark(placemark: ET.Element) -> bool:
    """Return whether a parsed placemark represents a device point marker."""
    if not has_point_geometry(placemark):
        return False
    if has_multi_geometry(placemark):
        return False
    if is_photo_placemark(placemark):
        return False

    name = visible_name(placemark)
    description = _collapsed_text(child_text(placemark, "description"))
    if "EUID=" in description.upper():
        return True
    return bool(DEVICE_NAME_RE.match(name))


def normalize_container_names(root: ET.Element) -> int:
    """Strip ``.kml`` suffixes from visible Document and Folder names."""
    renamed_count = 0
    for tag_name in ("Document", "Folder"):
        for container in iter_kml_descendants(root, tag_name):
            if next(iter_kml_children(container, "name"), None) is None:
                continue
            original_name = visible_name(container)
            normalized_name = normalize_container_name(original_name)
            if normalized_name != original_name:
                set_child_text(container, "name", normalized_name)
                renamed_count += 1
            else:
                set_child_text(container, "name", original_name)
    return renamed_count


def normalize_device_placemarks(
    root: ET.Element,
    *,
    sensor_rows: dict[str, dict[str, str]],
) -> dict[str, Any]:
    """Normalize device placemarks in a parsed KML tree and summarize the changes."""
    reference_style = find_reference_style(root)
    renamed_count = 0
    styled_count = 0
    description_count = 0
    sensor_devices: set[str] = set()
    parent_devices: set[str] = set()

    for placemark in iter_placemarks(root):
        if not is_style_target_placemark(placemark):
            continue

        device_point = is_device_point_placemark(placemark)

        if placemark_style_url(placemark) != reference_style:
            set_child_text(placemark, "styleUrl", reference_style)
            styled_count += 1
        else:
            set_child_text(placemark, "styleUrl", reference_style)

        if not device_point:
            continue

        if next(iter_kml_children(placemark, "name"), None) is None:
            continue
        original_name = visible_name(placemark)
        device_name, normalized = normalize_name(original_name)

        if device_name is not None and normalized != original_name:
            set_placemark_name(placemark, normalized)
            renamed_count += 1
        else:
            set_placemark_name(
                placemark,
                original_name if device_name is None else normalized,
            )

        raw_description = child_text(placemark, "description")
        updated_description = formatted_description(
            normalized,
            raw_description,
            sensor_rows=sensor_rows,
        )
        current_description = clean_kml_text(child_text(placemark, "description"))
        if current_description != clean_kml_text(updated_description):
            set_child_text(placemark, "description", updated_description)
            description_count += 1
        else:
            set_child_text(placemark, "description", updated_description)

        record_device_presence(
            device_name,
            normalized,
            sensor_devices=sensor_devices,
            parent_devices=parent_devices,
        )

    return build_normalization_summary(
        reference_style=reference_style,
        renamed_count=renamed_count,
        styled_count=styled_count,
        description_count=description_count,
        sensor_devices=sensor_devices,
        parent_devices=parent_devices,
    )
