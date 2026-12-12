"""Classify device and styling eligibility shared by KMZ maintenance commands.

A device marker can use a protected block-label style. Keep these facts independent
so sensor exports retain that device while normalization preserves its style.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from common.values.text_values import collapsed_text as _collapsed_text
from GIS.kmz.kml_text_helpers import is_photo_description
from common.gis.kml_tree_queries import (
    child_text,
    has_multi_geometry,
    has_point_geometry,
    placemark_style_url,
    visible_name,
)

_DEVICE_NAME_RE = re.compile(
    r"^(?:APOGEE|EM\d+|RAK\d+|RS485|SDI-12|SE0[1X]|SENSECAP|WT\d+)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PlacemarkRole:
    """Bind independent device and style eligibility before tree mutation.

    Attributes:
        device_point: Whether sensor exports include this point as a device.
        style_target: Whether normalization can replace this point's icon style.
    """

    device_point: bool
    style_target: bool


def classify_placemark(placemark: ET.Element) -> PlacemarkRole:
    """Classify a point once for sensor inclusion and normalization styling.

    Args:
        placemark: KML element before any name, style, or description changes.

    Returns:
        Independent device and style eligibility. Photos and non-point or mixed
        geometries have neither role. Other points can receive the reference style
        unless they use a block-label style. Device names or embedded EUID metadata
        determine sensor inclusion independently of block-label style protection.
    """
    if not has_point_geometry(placemark) or has_multi_geometry(placemark):
        return PlacemarkRole(device_point=False, style_target=False)
    name = visible_name(placemark)
    style = _collapsed_text(placemark_style_url(placemark))
    description = child_text(placemark, "description")
    if (
        name.upper().startswith("PHOTO ")
        or "photoicon" in style.lower()
        or "__image" in style.lower()
        or is_photo_description(description)
    ):
        return PlacemarkRole(device_point=False, style_target=False)
    device_point = "EUID=" in _collapsed_text(description).upper() or bool(
        _DEVICE_NAME_RE.match(name)
    )
    return PlacemarkRole(
        device_point=device_point,
        style_target=not style.startswith("#BlockLabelStyle"),
    )


__all__ = ["PlacemarkRole", "classify_placemark"]
