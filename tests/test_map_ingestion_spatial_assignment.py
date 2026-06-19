"""Tests for map ingestion spatial assignment helpers."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

from map.ingestion.spatial_assignment import assign_points_to_block
from map.ingestion.spatial_kml import parse_kml_polygons
from scripts.ihv_sorter.kml_blocks import blocks_for_point


def test_assign_points_to_block_from_single_polygon() -> None:
    """GPS points inside one block produce a high-confidence assignment."""

    polygons = {
        "H4": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]]
    }

    assignment = assign_points_to_block(
        [(-122.4001, 38.5001), (-122.4002, 38.5002)],
        polygons,
        boundary_source="fixture",
    )

    assert assignment == {
        "assignment_confidence": "high",
        "assignment_method": "gps_polygon_intersection",
        "block_counts": {"H4": 2},
        "block_id": "H4",
        "boundary_source": "fixture",
        "point_count": 2,
        "reasons": [],
        "suggested_block_id": "H4",
        "unmatched_point_count": 0,
    }


def test_assign_points_to_block_keeps_multi_block_hits_in_review() -> None:
    """Multi-block GPS evidence should not auto-route a destructive sorting candidate."""

    polygons = {
        "A": [[(-122.42, 38.49), (-122.40, 38.49), (-122.40, 38.51), (-122.42, 38.51)]],
        "B": [[(-122.40, 38.49), (-122.38, 38.49), (-122.38, 38.51), (-122.40, 38.51)]],
    }

    assignment = assign_points_to_block(
        [(-122.4100, 38.5000), (-122.3900, 38.5000), (-122.4101, 38.5001)],
        polygons,
    )

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "multi_block_gps_intersection"
    assert assignment["block_id"] is None
    assert assignment["suggested_block_id"] == "A"
    assert assignment["reasons"] == ["GPS points intersect multiple blocks"]


def test_assign_points_to_block_uses_shared_nearest_block_geometry() -> None:
    """GPS points outside polygons still receive a nearest-block review suggestion."""

    polygons = {
        "H4": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]]
    }

    assignment = assign_points_to_block([(-122.38, 38.52)], polygons)

    assert assignment["assignment_method"] == "nearest_block_review"
    assert assignment["suggested_block_id"] == "H4"
    assert assignment["nearest_block"] == "H4"
    assert assignment["nearest_block_distance_m"] > 0


def test_parse_kml_polygons_loads_block_files(tmp_path: Path) -> None:
    """KML block fixtures load into the same polygon shape used by assignment."""

    (tmp_path / "B_North.kml").write_text(
        """
        <kml>
          <Document>
            <name>B North.kml</name>
            <Placemark>
              <Polygon>
                <outerBoundaryIs>
                  <LinearRing>
                    <coordinates>
                      -122.41,38.49,0 -122.39,38.49,0
                      -122.39,38.51,0 -122.41,38.51,0
                    </coordinates>
                  </LinearRing>
                </outerBoundaryIs>
              </Polygon>
            </Placemark>
          </Document>
        </kml>
        """,
        encoding="utf-8",
    )

    polygons = parse_kml_polygons(tmp_path)

    assert sorted(polygons) == ["B North"]
    assert blocks_for_point(-122.4001, 38.5001, polygons) == ["B North"]


def test_parse_kml_polygons_loads_block_placemarks_from_kmz(tmp_path: Path) -> None:
    """The current KMZ boundary source is parsed from polygon placemarks."""

    kmz_path = tmp_path / "IHV.kmz"
    doc_kml = """
    <kml>
      <Document>
        <Placemark>
          <name>Sensor Point</name>
          <Point><coordinates>-122.4,38.5,0</coordinates></Point>
        </Placemark>
        <Placemark>
          <name>H4</name>
          <Polygon>
            <outerBoundaryIs>
              <LinearRing>
                <coordinates>
                  -122.41,38.49,0 -122.39,38.49,0
                  -122.39,38.51,0 -122.41,38.51,0
                </coordinates>
              </LinearRing>
            </outerBoundaryIs>
          </Polygon>
        </Placemark>
      </Document>
    </kml>
    """
    with ZipFile(kmz_path, "w") as archive:
        archive.writestr("doc.kml", doc_kml)

    polygons = parse_kml_polygons(kmz_path)

    assert sorted(polygons) == ["H4"]
    assert blocks_for_point(-122.4001, 38.5001, polygons) == ["H4"]


def test_current_ihv_kmz_loads_block_boundaries() -> None:
    """Keep map ingestion pointed at the checked-in current vineyard KMZ."""

    polygons = parse_kml_polygons(Path("GIS/IHV 2026-05-26.kmz"))

    assert len(polygons) >= 30
    assert "H4" in polygons
    assert "Sensor Point" not in polygons
