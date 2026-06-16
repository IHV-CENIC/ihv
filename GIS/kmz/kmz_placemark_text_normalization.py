"""Text fallback placemark normalization helpers for malformed KML payloads."""

from __future__ import annotations

from typing import Any

from GIS.kmz.kml_text_helpers import (
    PLACEMARK_RE,
    clean_kml_text,
    is_photo_description,
    parse_tag_content,
    set_tag_content,
)
from GIS.kmz.kmz_placemark_normalization import (
    DEVICE_NAME_RE,
    REFERENCE_NAMES,
    build_normalization_summary,
    formatted_description,
    is_block_label_style,
    is_photo_style,
    normalize_name,
    record_device_presence,
)
from GIS.scripts.text_normalization import normalize_text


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


__all__ = [
    "find_reference_style_text",
    "is_device_point_fragment",
    "is_style_target_fragment",
    "normalize_device_placemarks_text",
]
