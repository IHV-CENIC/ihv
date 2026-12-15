"""KML and KMZ boundary-loading regressions for spatial ingestion."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

from ingestion.spatial.spatial_kml import parse_kml_polygons, parse_spatial_boundary_polygons
from ingestion.spatial.blocks.polygon_lookup import blocks_for_point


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


def test_kml_and_kmz_members_share_malformed_document_policy(tmp_path: Path) -> None:
    """Return empty typed categories for malformed direct and archived KML documents."""

    kml_path = tmp_path / "malformed.kml"
    kml_path.write_text("<kml><Document>", encoding="utf-8")
    kmz_path = tmp_path / "malformed.kmz"
    with ZipFile(kmz_path, "w") as archive:
        archive.writestr("doc.kml", "<kml><Document>")

    for source in (kml_path, kmz_path):
        boundaries = parse_spatial_boundary_polygons(source)

        assert boundaries.vineyard_blocks == {}
        assert boundaries.ugcs_route_boundaries == {}


def test_current_ihv_kmz_loads_block_boundaries() -> None:
    """Keep map ingestion pointed at the checked-in current vineyard KMZ."""

    source = Path("gis/maps/IHV-2026-06-24.kmz")
    boundaries = parse_spatial_boundary_polygons(source)
    polygons = parse_kml_polygons(source)

    assert len(polygons) >= 30
    assert "H4" in polygons
    assert "Sensor Point" not in polygons
    assert sorted(boundaries.ugcs_route_boundaries) == [
        "Big 1/Still boundary",
        "Big 2/Still boundary",
        "Big 3/Still boundary",
        "Big 4/Still boundary",
        "C High PG boundary",
    ]
    assert not set(boundaries.ugcs_route_boundaries) & set(polygons)


def test_parse_spatial_boundaries_uses_metadata_not_name_suffix(tmp_path: Path) -> None:
    """A name cannot turn a block into a route or hide an explicitly typed UgCS route."""

    kml = tmp_path / "typed.kml"
    kml.write_text(
        """
        <kml><Document>
          <Placemark><name>North boundary</name><Polygon><outerBoundaryIs><LinearRing>
            <coordinates>-122,38 -121,38 -121,39</coordinates>
          </LinearRing></outerBoundaryIs></Polygon></Placemark>
          <Placemark><name>Route Alpha</name><styleUrl>#ugcs-route-boundary</styleUrl>
            <Polygon><outerBoundaryIs><LinearRing>
              <coordinates>-123,37 -120,37 -120,40</coordinates>
            </LinearRing></outerBoundaryIs></Polygon>
          </Placemark>
        </Document></kml>
        """,
        encoding="utf-8",
    )

    boundaries = parse_spatial_boundary_polygons(kml)

    assert sorted(boundaries.vineyard_blocks) == ["North boundary"]
    assert sorted(boundaries.ugcs_route_boundaries) == ["Route Alpha"]
    assert sorted(parse_kml_polygons(kml)) == ["North boundary"]
