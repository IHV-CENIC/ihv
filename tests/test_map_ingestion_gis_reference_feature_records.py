"""Regression coverage for direct GIS reference query and feature-record owners."""

from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

from GIS.scripts.xml_namespaces import local_name
from map.ingestion import gis_reference_feature_records, gis_reference_kml_queries
from map.ingestion.gis_reference_feature_records import (
    feature_records,
    normalize_kmz_resource_path,
)
from map.ingestion.gis_reference_kml_queries import (
    direct_text,
    document,
    serialized_elements,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
KML_MODULE = REPO_ROOT / "map" / "ingestion" / "gis_reference_kml.py"


def _root() -> ET.Element:
    """Return a namespace-qualified document with local and external references."""
    return ET.fromstring(
        """
        <kml xmlns="http://www.opengis.net/kml/2.2">
          <Document id="document-1">
            <name>Fixture GIS</name>
            <Style id="style-1" />
            <Folder>
              <name>North</name>
              <Placemark>
                <description><![CDATA[
                  <img src="./files/photo.jpg"><a href="https://example.com/map.png">
                ]]></description>
                <Point><coordinates>-122.1,38.1,10</coordinates></Point>
              </Placemark>
            </Folder>
          </Document>
        </kml>
        """
    )


def test_query_owner_reads_namespaced_document_metadata_and_definitions() -> None:
    """Share XML local names while retaining KML queries and definition serialization."""
    root = _root()
    kml_document = document(root)

    assert local_name(kml_document.tag) == "Document"
    assert local_name("Placemark") == "Placemark"
    assert direct_text(kml_document, "name") == "Fixture GIS"
    assert [style["id"] for style in serialized_elements(root, {"Style"})] == ["style-1"]


def test_feature_owner_projects_hierarchy_geometry_and_local_resources() -> None:
    """Keep feature identity, hierarchy, geometry, and resource joins together."""
    features, containers = feature_records(_root(), "fixture-archive")

    assert [container["path"] for container in containers] == [
        ["Fixture GIS"],
        ["Fixture GIS", "North"],
    ]
    assert features[0]["archive_id"] == "fixture-archive"
    assert features[0]["feature_id"] == "placemark:0001"
    assert features[0]["feature_kind"] == "Point"
    assert features[0]["coordinate_count"] == 1
    assert features[0]["resource_references"] == ["files/photo.jpg"]
    assert normalize_kmz_resource_path("./files/photo.jpg") == "files/photo.jpg"


def test_projection_owners_are_direct_without_parser_forwarding() -> None:
    """Prevent query and feature APIs from becoming parser compatibility exports."""
    source = KML_MODULE.read_text(encoding="utf-8")

    assert gis_reference_kml_queries.__all__ == [
        "direct_text",
        "document",
        "serialized_elements",
    ]
    assert not hasattr(gis_reference_kml_queries, "local_name")
    assert gis_reference_kml_queries._local_name is local_name
    assert gis_reference_feature_records._local_name is local_name
    assert gis_reference_feature_records.__all__ == [
        "feature_records",
        "normalize_kmz_resource_path",
    ]
    assert "_feature_owner.feature_records" in source
    assert "_query_owner.serialized_elements" in source
    assert "def _feature_records(" not in source
    assert "def _direct_text(" not in source
