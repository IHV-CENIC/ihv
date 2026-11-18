"""Regression coverage for complete KMZ-to-PostGIS reference migration."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any
import zipfile

from ingestion.spatial.gis_reference_archive import (
    DEFAULT_GIS_REFERENCE_ID,
    DEFAULT_GIS_REFERENCE_SOURCE,
    archive_summary,
    build_gis_reference_archive,
)
from ingestion.spatial.gis_reference_kml import parse_gis_reference_kml
from ingestion.catalog.live_catalog import LiveCatalogStore


REPO_ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_MODULE = REPO_ROOT / "ingestion/spatial/gis_reference_archive.py"


class _Cursor:
    """Record every statement its connection runs, in execution order."""

    def __init__(self, connection: "_Connection") -> None:
        self.connection = connection

    def __enter__(self) -> "_Cursor":
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def execute(self, query: str, params: Any = None) -> None:
        self.connection.executed.append((query, params))

    def fetchone(self) -> None:
        return None


class _Connection:
    """Hand out one cursor and keep every statement it executed."""

    def __init__(self) -> None:
        self.executed: list[tuple[str, Any]] = []

    def __enter__(self) -> "_Connection":
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def cursor(self) -> _Cursor:
        return _Cursor(self)


def test_kml_parser_composes_hierarchy_geometry_and_embedded_references() -> None:
    """Compose KML projections without involving ZIP retention or PostGIS."""
    payload = b"""\
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>Fixture GIS</name>
    <Style id="style-1" />
    <Schema id="schema-1" name="fixture" />
    <Folder id="folder-1">
      <name>Block F</name>
      <Placemark id="feature-1">
        <name>Mixed capture</name>
        <styleUrl>#style-1</styleUrl>
        <description><![CDATA[<img src="./files/photo.jpg">]]></description>
        <ExtendedData><Data name="acreage"><value>4.5</value></Data></ExtendedData>
        <MultiGeometry>
          <Point><coordinates>-122.1,38.1,10</coordinates></Point>
          <LineString><coordinates>-122.1,38.1 -122.2,38.2,20</coordinates></LineString>
        </MultiGeometry>
      </Placemark>
    </Folder>
  </Document>
</kml>
"""

    parsed = parse_gis_reference_kml(payload, archive_id="fixture-archive")

    assert parsed.document_name == "Fixture GIS"
    assert [container["path"] for container in parsed.containers] == [
        ["Fixture GIS"],
        ["Fixture GIS", "Block F"],
    ]
    assert parsed.geometry_counts == {"GeometryCollection": 1}
    assert [style["id"] for style in parsed.styles] == ["style-1"]
    assert [schema["id"] for schema in parsed.schemas] == ["schema-1"]
    feature = parsed.features[0]
    assert feature["archive_id"] == "fixture-archive"
    assert feature["feature_kind"] == "GeometryCollection"
    assert feature["container_path"] == ["Fixture GIS", "Block F"]
    assert feature["coordinate_count"] == 3
    assert feature["resource_references"] == ["files/photo.jpg"]
    assert feature["extended_data"] == [{"kind": "Data", "name": "acreage", "value": "4.5"}]


def test_archive_owner_hides_projection_stages_and_keeps_geometry_independent() -> None:
    """Expose the retained archive contract while keeping reusable geometry separate."""
    from ingestion.spatial import gis_reference_archive as owner

    assert owner.__all__ == [
        "DEFAULT_GIS_REFERENCE_ID",
        "DEFAULT_GIS_REFERENCE_SOURCE",
        "GisReferenceArchive",
        "archive_summary",
        "build_gis_reference_archive",
    ]
    source = ARCHIVE_MODULE.read_text(encoding="utf-8")
    assert "_kml_owner.parse_gis_reference_kml" in source
    assert "def _geometry(" not in source


def test_checked_in_kmz_builds_a_complete_queryable_archive() -> None:
    """Every source entry is retained while all placemarks become feature rows."""

    archive = build_gis_reference_archive()

    assert archive.archive_id == DEFAULT_GIS_REFERENCE_ID
    assert Path(archive.source_uri) == DEFAULT_GIS_REFERENCE_SOURCE
    assert archive_summary(archive) == {
        "archive_id": "ihv-2026-06-24",
        "source_uri": "GIS/maps/IHV-2026-06-24.kmz",
        "archive_sha256": "0c07b37c933c067f828ba8989792bc741959271c857f66116e33d34f7a9bcb3a",
        "archive_byte_size": 13_788_996,
        "kml_sha256": "0ca0f913de9b4e25f9c082f687f5bc371ad2175cb52875e82fba65518dd08060",
        "kml_byte_size": 297_961,
        "entry_count": 56,
        "feature_count": 228,
        "resource_count": 55,
        "geometry_counts": {
            "LineString": 2,
            "MultiPolygon": 39,
            "Point": 182,
            "Polygon": 5,
        },
    }
    assert len(archive.record["containers"]) == 76
    assert len(archive.record["styles"]) == 293
    assert len(archive.record["schemas"]) == 39
    assert len({feature["feature_id"] for feature in archive.features}) == 228
    assert all(feature["kml_xml"] for feature in archive.features)
    assert all(len(feature["container_path"]) >= 1 for feature in archive.features)


def test_archive_and_resource_payloads_match_every_source_entry() -> None:
    """Binary retention proves byte parity even for unreferenced embedded photos."""

    archive = build_gis_reference_archive()

    assert hashlib.sha256(archive.archive_payload).hexdigest() == archive.sha256
    with zipfile.ZipFile(DEFAULT_GIS_REFERENCE_SOURCE) as source:
        assert archive.kml_payload == source.read("doc.kml")
        assert {resource["resource_path"] for resource in archive.resources} == {
            info.filename for info in source.infolist() if info.filename != "doc.kml"
        }
        for resource in archive.resources:
            payload = source.read(resource["resource_path"])
            assert resource["payload"] == payload
            assert resource["sha256"] == hashlib.sha256(payload).hexdigest()


def test_live_gis_reference_save_replaces_children_atomically_and_audits() -> None:
    """One archive save owns the binary, features, resources, and migration audit."""

    archive = build_gis_reference_archive()
    connection = _Connection()

    path = LiveCatalogStore(connection).gis_reference.save(archive)

    queries = "\n".join(query for query, _params in connection.executed)
    assert path == "postgresql://gis.map_catalog_gis_archives/ihv-2026-06-24"
    assert "insert into gis.map_catalog_gis_archives" in queries
    assert "delete from gis.map_catalog_gis_features" in queries
    assert "delete from gis.map_catalog_gis_resources" in queries
    assert queries.count("insert into gis.map_catalog_gis_features") == 228
    assert queries.count("insert into gis.map_catalog_gis_resources") == 55
    assert "ST_Force3D" in queries
    assert any(
        isinstance(params, tuple) and len(params) > 2 and params[2] == "gis_reference_migrated"
        for _query, params in connection.executed
    )
