"""Contracts for shared device inclusion and protected KMZ styling."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from GIS.kmz.kmz_placemark_roles import classify_placemark
from common.gis.kml_tree_queries import KML


@pytest.mark.parametrize(
    ("name", "style", "description", "geometry", "device", "restyle"),
    [
        ("SE0X-LS-2", "#sensor", "", "Point", True, True),
        ("Field marker", "#sensor", "EUID=abcd", "Point", True, True),
        ("Field marker", "#sensor", "EUID: abcd", "Point", False, True),
        ("Ground Rod", "#sensor", "", "Point", False, True),
        ("SE0X-LS-2", "#BlockLabelStyle50Opaque", "", "Point", True, False),
        ("Block anchor", "#BlockLabelStyle50Opaque", "", "Point", False, False),
        ("PHOTO SE0X-LS-2", "#sensor", "EUID=abcd", "Point", False, False),
        ("SE0X-LS-2", "#PhotoIcon1", "", "Point", False, False),
        ("SE0X-LS-2", "#marker__image", "", "Point", False, False),
        ("SE0X-LS-2", "#sensor", '<img src="photo.jpg">', "Point", False, False),
        ("SE0X-LS-2", "#sensor", "EUID=abcd", "Polygon", False, False),
        ("SE0X-LS-2", "#sensor", "", "MultiGeometry", False, False),
    ],
)
def test_placemark_roles_keep_device_and_style_eligibility_independent(
    name: str,
    style: str,
    description: str,
    geometry: str,
    device: bool,
    restyle: bool,
) -> None:
    """Retain protected device markers and reject photos or mixed geometry."""
    placemark = ET.Element(f"{KML}Placemark")
    ET.SubElement(placemark, f"{KML}name").text = name
    ET.SubElement(placemark, f"{KML}styleUrl").text = style
    ET.SubElement(placemark, f"{KML}description").text = description
    if geometry == "MultiGeometry":
        ET.SubElement(ET.SubElement(placemark, f"{KML}{geometry}"), f"{KML}Point")
    else:
        ET.SubElement(placemark, f"{KML}{geometry}")
    before = ET.tostring(placemark)

    role = classify_placemark(placemark)

    assert role.device_point is device
    assert role.style_target is restyle
    assert ET.tostring(placemark) == before
