"""Regression tests for UgCS route-boundary KML extraction."""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from common.gis.kml_tree_queries import KML_NS, visible_name
from common.gis.coordinate_parsing import parse_kml_coordinate_points
from GIS.scripts.extract_ugcs_route_boundaries import export_route_boundaries
from GIS.scripts.ugcs_route_boundaries import extract_route_boundaries
from GIS.scripts.ugcs_route_summary_rows import route_summary_rows
from GIS.scripts.ugcs_route_sources import SourcePayload


def _ugcs_point(lat: float, lon: float, *, radians: bool = True) -> dict[str, float | str]:
    """Build one UgCS-like point payload."""
    return {
        "latitude": math.radians(lat) if radians else lat,
        "longitude": math.radians(lon) if radians else lon,
        "altitude": 0.0,
        "altitudeType": "AGL",
    }


def _sample_source() -> SourcePayload:
    """Return a UgCS-like payload with polygons, duplicate names, and skipped routes."""
    return SourcePayload(
        name="Mission of 1_7_2026 12:11 PM.json",
        uri="s3://bucket/ugcs/Mission of 1_7_2026 12:11 PM.json",
        payload={
            "mission": {
                "name": "Mission 1/7",
                "routes": [
                    {
                        "name": "Big 2/Still",
                        "segments": [
                            {"type": "Waypoint", "point": _ugcs_point(38.45, -122.9)},
                            {
                                "type": "Photogrammetry",
                                "polygon": {
                                    "points": [
                                        _ugcs_point(38.45, -122.9),
                                        _ugcs_point(38.46, -122.9),
                                        _ugcs_point(38.46, -122.91),
                                    ]
                                },
                            },
                        ],
                    },
                    {
                        "name": "Waypoint Only",
                        "segments": [
                            {"type": "Waypoint", "point": _ugcs_point(38.45, -122.9)}
                        ],
                    },
                    {
                        "name": "Duplicate",
                        "segments": [
                            {
                                "type": "Perimeter",
                                "polygon": {
                                    "points": [
                                        _ugcs_point(38.5, -123.0, radians=False),
                                        _ugcs_point(38.51, -123.0, radians=False),
                                        _ugcs_point(38.51, -123.01, radians=False),
                                        _ugcs_point(38.5, -123.0, radians=False),
                                    ]
                                },
                            }
                        ],
                    },
                    {
                        "name": "Duplicate",
                        "segments": [
                            {
                                "type": "Perimeter",
                                "polygon": {
                                    "points": [
                                        _ugcs_point(38.6, -123.1, radians=False),
                                        _ugcs_point(38.61, -123.1, radians=False),
                                        _ugcs_point(38.61, -123.11, radians=False),
                                    ]
                                },
                            }
                        ],
                    },
                ],
            }
        },
    )


def test_extract_route_boundaries_converts_radians_and_closes_rings() -> None:
    """Convert UgCS radian coordinates to KML degrees and close open polygon rings."""
    routes, skipped = extract_route_boundaries(_sample_source())

    assert skipped == ["Waypoint Only"]
    assert [route.route_name for route in routes] == ["Big 2/Still", "Duplicate", "Duplicate"]
    first_ring = routes[0].polygons[0].points
    assert first_ring[0].latitude == pytest.approx(38.45)
    assert first_ring[0].longitude == pytest.approx(-122.9)
    assert first_ring[-1].latitude == pytest.approx(first_ring[0].latitude)
    assert first_ring[-1].longitude == pytest.approx(first_ring[0].longitude)


def test_export_route_boundaries_writes_source_folders_and_manifest(tmp_path: Path) -> None:
    """Write route KML files under source-stem folders with unique route filenames."""
    output_dir = tmp_path / "boundaries"
    manifest = export_route_boundaries([_sample_source()], output_dir)

    assert manifest["source_count"] == 1
    assert manifest["route_count"] == 4
    assert manifest["boundary_route_count"] == 3
    assert manifest["boundary_polygon_count"] == 3
    assert manifest["kml_file_count"] == 3

    source_dir = output_dir / "Mission of 1_7_2026 12-11 PM"
    assert sorted(path.name for path in source_dir.iterdir()) == [
        "Big 2 - Still.kml",
        "Duplicate-2.kml",
        "Duplicate.kml",
    ]
    assert json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))["sources"][
        0
    ]["skipped_routes_without_boundaries"] == ["Waypoint Only"]

    root = ET.parse(source_dir / "Big 2 - Still.kml").getroot()
    placemark = root.find(".//kml:Placemark", KML_NS)
    assert placemark is not None
    assert visible_name(placemark) == "Big 2/Still boundary"
    coordinates = placemark.findtext(".//kml:coordinates", namespaces=KML_NS)
    assert coordinates is not None
    points = parse_kml_coordinate_points(coordinates)
    assert points[0] == pytest.approx((-122.9, 38.45))
    assert points[-1] == pytest.approx(points[0])


def test_summary_kml_links_match_the_boundary_export_plan(tmp_path: Path) -> None:
    """Summary links use the same duplicate-safe paths as emitted route KML files."""

    output_dir = tmp_path / "boundaries"
    manifest = export_route_boundaries([_sample_source()], output_dir)
    rows = route_summary_rows(_sample_source())

    assert [row["route_kml"] for row in rows] == [
        "Mission of 1_7_2026 12-11 PM/Big 2 - Still.kml",
        "",
        "Mission of 1_7_2026 12-11 PM/Duplicate.kml",
        "Mission of 1_7_2026 12-11 PM/Duplicate-2.kml",
    ]
    assert [row["route_kml"] for row in rows if row["route_kml"]] == manifest["sources"][0][
        "kml_files"
    ]
