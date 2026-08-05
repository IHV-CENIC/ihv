"""Regression coverage for complete KMZ-to-PostGIS reference migration."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any
import zipfile

from map.ingestion.gis_reference_archive import (
    DEFAULT_GIS_REFERENCE_ID,
    DEFAULT_GIS_REFERENCE_SOURCE,
    archive_summary,
    build_gis_reference_archive,
)
from map.ingestion.live_catalog import LiveCatalogStore


class _Cursor:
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
    def __init__(self) -> None:
        self.executed: list[tuple[str, Any]] = []

    def __enter__(self) -> "_Connection":
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def cursor(self) -> _Cursor:
        return _Cursor(self)


def test_checked_in_kmz_builds_a_complete_queryable_archive() -> None:
    """Every source entry is retained while all placemarks become feature rows."""

    archive = build_gis_reference_archive()

    assert archive.archive_id == DEFAULT_GIS_REFERENCE_ID
    assert Path(archive.source_uri) == DEFAULT_GIS_REFERENCE_SOURCE
    assert archive_summary(archive) == {
        "archive_id": "ihv-2026-06-24",
        "source_uri": "GIS/IHV-2026-06-24.kmz",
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
