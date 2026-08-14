"""KML and KMZ boundary-loading regressions for spatial ingestion."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

from map.ingestion.spatial_kml import parse_kml_polygons
from scripts.ihv_sorter.block_polygon_lookup import blocks_for_point


def test_parse_kml_polygons_loads_block_files(tmp_path: Path) -> None:
    """Load KML block fixtures into the polygon shape used by assignment."""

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
    """Parse block-polygon placemarks while excluding point placemarks from a KMZ."""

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

    polygons = parse_kml_polygons(Path("GIS/IHV-2026-06-24.kmz"))

    assert len(polygons) >= 30
    assert "H4" in polygons
    assert "Sensor Point" not in polygons
