"""Placemark normalization helpers for the KMZ normalization script."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

from GIS.scripts.se0x_names import normalize_kmz_name, se0x_parent_name
from GIS.scripts.text_normalization import normalize_text

from GIS.kmz.kml_text_helpers import (
    PLACEMARK_RE,
    clean_kml_text,
    is_photo_description,
    parse_tag_content,
    set_tag_content,
)
from GIS.kmz.kmz_sensor_description import description_fields, render_description

KML_NS = {"kml": "http://www.opengis.net/kml/2.2"}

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
    cleaned = normalize_text(name)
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
    normalized = normalize_text(style).lower()
    return "photoicon" in normalized or "__image" in normalized


def is_block_label_style(style: str) -> bool:
    """Return whether a placemark uses the block-label anchor style."""
    return normalize_text(style).startswith("#BlockLabelStyle")


def find_reference_style_text(kml_text: str) -> str:
    """Find the reference SE0X style URL inside regex-parsed KML text."""
    for fragment in PLACEMARK_RE.findall(kml_text):
        name = normalize_text(clean_kml_text(parse_tag_content(fragment, "name"))).upper()
        if name not in REFERENCE_NAMES:
            continue
        style = normalize_text(clean_kml_text(parse_tag_content(fragment, "styleUrl")))
        if style:
            return style
    raise ValueError("Could not find reference SE0X-LS-2 Sensor 1 / SOIL 1 styleUrl")


def is_device_point_fragment(fragment: str) -> bool:
    """Return whether a regex-parsed placemark fragment represents a device point."""
    if "<Point" not in fragment or "<MultiGeometry" in fragment:
        return False
    name = normalize_text(clean_kml_text(parse_tag_content(fragment, "name")))
    style = normalize_text(clean_kml_text(parse_tag_content(fragment, "styleUrl")))
    raw_description = parse_tag_content(fragment, "description")
    description = normalize_text(clean_kml_text(raw_description))
    name_upper = name.upper()
    if (
        name_upper.startswith("PHOTO ")
        or is_photo_style(style)
        or is_photo_description(raw_description)
    ):
        return False
    if "EUID=" in description.upper():
        return True
    return bool(DEVICE_NAME_RE.match(name))


def is_style_target_fragment(fragment: str) -> bool:
    """Return whether a regex-parsed placemark should inherit the purple cross style."""
    if "<Point" not in fragment or "<MultiGeometry" in fragment:
        return False
    name = normalize_text(clean_kml_text(parse_tag_content(fragment, "name"))).upper()
    style = normalize_text(clean_kml_text(parse_tag_content(fragment, "styleUrl")))
    raw_description = parse_tag_content(fragment, "description")
    if is_block_label_style(style):
        return False
    if (
        name.startswith("PHOTO ")
        or is_photo_style(style)
        or is_photo_description(raw_description)
    ):
        return False
    return True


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


def normalize_device_placemarks_text(
    kml_payload: bytes,
    *,
    sensor_rows: dict[str, dict[str, str]],
) -> tuple[bytes, dict[str, Any]]:
    """Normalize device placemarks in raw KML text when XML parsing is unavailable."""
    text = kml_payload.decode("utf-8", errors="ignore")
    reference_style = find_reference_style_text(text)
    renamed_count = 0
    styled_count = 0
    description_count = 0
    sensor_devices: set[str] = set()
    parent_devices: set[str] = set()

    parts: list[str] = []
    cursor = 0
    for match in PLACEMARK_RE.finditer(text):
        start, end = match.span()
        fragment = match.group(0)
        parts.append(text[cursor:start])

        if not is_style_target_fragment(fragment):
            parts.append(fragment)
            cursor = end
            continue

        device_point = is_device_point_fragment(fragment)

        current_style = normalize_text(clean_kml_text(parse_tag_content(fragment, "styleUrl")))
        if current_style != reference_style:
            styled_count += 1
        fragment = set_tag_content(fragment, "styleUrl", reference_style)

        if not device_point:
            parts.append(fragment)
            cursor = end
            continue

        original_name = normalize_text(clean_kml_text(parse_tag_content(fragment, "name")))
        device_name, normalized = normalize_name(original_name)
        if device_name is not None and normalized != original_name:
            renamed_count += 1
        fragment = set_tag_content(fragment, "name", normalized)

        raw_description = parse_tag_content(fragment, "description")
        updated_description = formatted_description(
            normalized,
            raw_description,
            sensor_rows=sensor_rows,
        )
        if clean_kml_text(raw_description) != clean_kml_text(updated_description):
            description_count += 1
        fragment = set_tag_content(fragment, "description", updated_description)

        record_device_presence(
            device_name,
            normalized,
            sensor_devices=sensor_devices,
            parent_devices=parent_devices,
        )

        parts.append(fragment)
        cursor = end

    parts.append(text[cursor:])
    return "".join(parts).encode("utf-8"), build_normalization_summary(
        reference_style=reference_style,
        renamed_count=renamed_count,
        styled_count=styled_count,
        description_count=description_count,
        sensor_devices=sensor_devices,
        parent_devices=parent_devices,
    )


def find_reference_style(root: ET.Element) -> str:
    """Find the reference SE0X style URL in the parsed KML tree."""
    for placemark in root.findall(".//kml:Placemark", KML_NS):
        name_el = placemark.find("kml:name", KML_NS)
        style_el = placemark.find("kml:styleUrl", KML_NS)
        name = normalize_text(name_el.text if name_el is not None else None).upper()
        if name in REFERENCE_NAMES and style_el is not None and normalize_text(style_el.text):
            return normalize_text(style_el.text)
    raise ValueError("Could not find reference SE0X-LS-2 Sensor 1 / SOIL 1 styleUrl")


def is_photo_placemark(placemark: ET.Element) -> bool:
    """Return whether a parsed placemark is a photo marker rather than a device."""
    name_el = placemark.find("kml:name", KML_NS)
    style_el = placemark.find("kml:styleUrl", KML_NS)
    description_el = placemark.find("kml:description", KML_NS)
    name = normalize_text(name_el.text if name_el is not None else None).upper()
    style = normalize_text(style_el.text if style_el is not None else None)
    raw_description = description_el.text if description_el is not None else ""
    return (
        name.startswith("PHOTO ")
        or is_photo_style(style)
        or is_photo_description(raw_description)
    )


def is_style_target_placemark(placemark: ET.Element) -> bool:
    """Return whether a parsed placemark should inherit the purple cross style."""
    if placemark.find("kml:Point", KML_NS) is None:
        return False
    if placemark.find("kml:MultiGeometry", KML_NS) is not None:
        return False
    style_el = placemark.find("kml:styleUrl", KML_NS)
    style = normalize_text(style_el.text if style_el is not None else None)
    if is_block_label_style(style):
        return False
    return not is_photo_placemark(placemark)


def is_device_point_placemark(placemark: ET.Element) -> bool:
    """Return whether a parsed placemark represents a device point marker."""
    if placemark.find("kml:Point", KML_NS) is None:
        return False
    if placemark.find("kml:MultiGeometry", KML_NS) is not None:
        return False
    if is_photo_placemark(placemark):
        return False

    name_el = placemark.find("kml:name", KML_NS)
    description_el = placemark.find("kml:description", KML_NS)
    name = normalize_text(name_el.text if name_el is not None else None)
    description = normalize_text(description_el.text if description_el is not None else None)
    if "EUID=" in description.upper():
        return True
    return bool(DEVICE_NAME_RE.match(name))


def normalize_container_names(root: ET.Element) -> int:
    """Strip ``.kml`` suffixes from visible Document and Folder names."""
    renamed_count = 0
    for tag_name in ("Document", "Folder"):
        for container in root.findall(f".//kml:{tag_name}", KML_NS):
            name_el = container.find("kml:name", KML_NS)
            if name_el is None:
                continue
            original_name = normalize_text(name_el.text)
            normalized_name = normalize_container_name(name_el.text)
            if normalized_name != original_name:
                name_el.text = normalized_name
                renamed_count += 1
            else:
                name_el.text = original_name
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

    for placemark in root.findall(".//kml:Placemark", KML_NS):
        if not is_style_target_placemark(placemark):
            continue

        device_point = is_device_point_placemark(placemark)

        style_el = placemark.find("kml:styleUrl", KML_NS)
        if style_el is None:
            style_el = ET.SubElement(placemark, "{http://www.opengis.net/kml/2.2}styleUrl")
        if normalize_text(style_el.text) != reference_style:
            style_el.text = reference_style
            styled_count += 1
        else:
            style_el.text = reference_style

        if not device_point:
            continue

        name_el = placemark.find("kml:name", KML_NS)
        if name_el is None:
            continue
        original_name = normalize_text(name_el.text)
        device_name, normalized = normalize_name(original_name)

        if device_name is not None and normalized != original_name:
            name_el.text = normalized
            renamed_count += 1
        else:
            name_el.text = original_name if device_name is None else normalized

        description_el = placemark.find("kml:description", KML_NS)
        raw_description = (
            description_el.text if description_el is not None and description_el.text else ""
        )
        updated_description = formatted_description(
            normalized,
            raw_description,
            sensor_rows=sensor_rows,
        )
        if description_el is None:
            description_el = ET.SubElement(
                placemark,
                "{http://www.opengis.net/kml/2.2}description",
            )
        current_description = clean_kml_text(description_el.text)
        if current_description != clean_kml_text(updated_description):
            description_el.text = updated_description
            description_count += 1
        else:
            description_el.text = updated_description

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
