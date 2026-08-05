"""Regression coverage for sorter block-context taxonomy."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from scripts.ihv_sorter.orchestration_support import load_block_context


def test_load_block_context_excludes_ugcs_route_boundaries(tmp_path: Path) -> None:
    """A mixed manual source cannot promote a multi-block route envelope to a block."""

    source = tmp_path / "boundaries.kmz"
    payload = """
        <kml><Document>
          <Placemark><name>Ca</name><Polygon><outerBoundaryIs><LinearRing>
            <coordinates>-122,38 -121,38 -121,39</coordinates>
          </LinearRing></outerBoundaryIs></Polygon></Placemark>
          <Placemark><name>Big 1/Still boundary</name><Polygon><outerBoundaryIs><LinearRing>
            <coordinates>-123,37 -120,37 -120,40</coordinates>
          </LinearRing></outerBoundaryIs></Polygon></Placemark>
        </Document></kml>
        """
    with ZipFile(source, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("doc.kml", payload)

    polygons, bounds, ordering = load_block_context(source)

    assert set(polygons) == {"Ca"}
    assert set(bounds) == {"Ca"}
    assert ordering == {"Ca": 0}
