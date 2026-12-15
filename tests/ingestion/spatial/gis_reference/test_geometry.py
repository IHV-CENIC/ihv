"""Regression coverage for the direct GIS reference geometry owner."""

from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from common.gis.xml_namespaces import local_name
from ingestion.spatial.gis_reference import geometry as gis_reference_geometry
from ingestion.spatial.gis_reference import archive as gis_reference_archive
from ingestion.spatial.gis_reference import kml
from ingestion.spatial.gis_reference.geometry import (
    count_geometry_coordinates,
    is_kml_geometry,
    parse_kml_geometry,
)


REPO_ROOT = Path(__file__).resolve().parents[4]
KML_MODULE = REPO_ROOT / "ingestion/spatial/gis_reference/kml.py"


def _element(payload: str) -> ET.Element:
    """Parse one namespace-free KML geometry fixture."""
    return ET.fromstring(payload)


def test_geometry_owner_collapses_homogeneous_children_and_counts_coordinates() -> None:
    """Keep recursive conversion and coordinate counting on the direct owner."""
    element = _element(
        """
        <MultiGeometry>
          <Point><coordinates>-122.1,38.1,10</coordinates></Point>
          <Point><coordinates>-122.2,38.2</coordinates></Point>
        </MultiGeometry>
        """
    )

    geometry = parse_kml_geometry(element)

    assert is_kml_geometry(element)
    assert geometry == {
        "type": "MultiPoint",
        "coordinates": [[-122.1, 38.1, 10.0], [-122.2, 38.2, 0.0]],
    }
    assert count_geometry_coordinates(geometry) == 2


def test_geometry_owner_retains_polygon_rings_and_mixed_collections() -> None:
    """Preserve polygon rings and mixed child ordering through GeoJSON conversion."""
    element = _element(
        """
        <MultiGeometry>
          <Polygon>
            <outerBoundaryIs><LinearRing><coordinates>
              -122,38 -121,38 -121,39 -122,38
            </coordinates></LinearRing></outerBoundaryIs>
          </Polygon>
          <LineString><coordinates>-122,38 -121,39,20</coordinates></LineString>
        </MultiGeometry>
        """
    )

    geometry = parse_kml_geometry(element)

    assert geometry is not None
    assert geometry["type"] == "GeometryCollection"
    assert [child["type"] for child in geometry["geometries"]] == [
        "Polygon",
        "LineString",
    ]
    assert count_geometry_coordinates(geometry) == 6


def test_geometry_owner_rejects_nonnumeric_retained_coordinates() -> None:
    """Keep malformed retained coordinates visible instead of silently dropping them."""
    element = _element("<Point><coordinates>west,38</coordinates></Point>")

    with pytest.raises(ValueError):
        parse_kml_geometry(element)


def test_geometry_owner_is_direct_without_kml_reexports() -> None:
    """Keep the document composer free of geometry implementation and forwarding APIs."""
    source = KML_MODULE.read_text(encoding="utf-8")

    assert gis_reference_geometry._local_name is local_name
    assert gis_reference_geometry.__all__ == [
        "count_geometry_coordinates",
        "is_kml_geometry",
        "parse_kml_geometry",
    ]
    assert all(
        name not in vars(owner)
        for owner in (gis_reference_archive, kml)
        for name in gis_reference_geometry.__all__
    )
    assert "_geometry_owner.parse_kml_geometry" in source
    assert "def _coordinates(" not in source
    assert "def _multi_geometry(" not in source
