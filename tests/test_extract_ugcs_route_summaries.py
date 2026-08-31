"""Regression tests for UgCS route summary CSV exports."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import pytest

from GIS.scripts import (
    ugcs_route_segment_values,
    ugcs_route_summary_rows,
    ugcs_route_summary_segments,
)
from GIS.scripts.extract_ugcs_route_summaries import export_route_summaries
from GIS.scripts.ugcs_route_summary_rows import route_summary_rows
from GIS.scripts.ugcs_route_sources import SourcePayload


def _point(lat: float, lon: float) -> dict[str, float | str]:
    """Build one UgCS-like radian point payload."""

    return {
        "latitude": math.radians(lat),
        "longitude": math.radians(lon),
        "altitude": 80.0,
        "altitudeType": "AGL",
    }


def _source() -> SourcePayload:
    """Return a UgCS-like route payload with vehicle and pattern metadata."""

    return SourcePayload(
        name="Mission of 1_7_2026 12:11 PM.json",
        uri="s3://bucket/ugcs/Mission of 1_7_2026 12:11 PM.json",
        payload={
            "vehicleProfiles": [
                {
                    "name": "DJI Mavic 3 Multispectral",
                    "vehicleType": "MULTICOPTER",
                    "platformCode": "DjiMavic3Multispectral",
                    "parameters": {
                        "maxHorizontalSpeed": 15.0,
                        "maxFlightTime": 2700.0,
                    },
                }
            ],
            "mission": {
                "name": "Mission 1/7",
                "creationTime": 1767225600000,
                "routes": [
                    {
                        "name": "H4 Stills",
                        "creationTime": 1767225600000,
                        "vehicleProfile": "DJI Mavic 3 Multispectral",
                        "safeAltitude": 50.0,
                        "maxAltitude": 1500.0,
                        "initialSpeed": 5.0,
                        "maxSpeed": 0.0,
                        "failsafes": {"rcLost": "CONTINUE"},
                        "cornerRadius": 20.0,
                        "segments": [
                            {
                                "type": "Waypoint",
                                "point": _point(38.5001, -122.4001),
                                "actions": [{"type": "CameraTrigger", "state": "SINGLE_SHOT"}],
                                "parameters": {"speed": 15.0, "altitudeType": "AGL"},
                            },
                            {
                                "type": "Photogrammetry",
                                "actions": [{"type": "CameraSeriesByDistance"}],
                                "polygon": {
                                    "points": [
                                        _point(38.5, -122.401),
                                        _point(38.501, -122.401),
                                        _point(38.501, -122.4),
                                    ]
                                },
                                "parameters": {
                                    "camera": "DJI Mavic 3 (Multispectral)",
                                    "altitudeType": "SMART_AGL",
                                    "groundSampleDistance": 4.0,
                                    "overlapForward": 85.0,
                                    "overlapSide": 80.0,
                                    "speed": 12.0,
                                },
                            },
                        ],
                    }
                ],
            },
        },
    )


def test_route_segment_summary_has_one_direct_owner() -> None:
    """Keep segment interpretation outside mission and vehicle CSV row assembly."""

    segments = _source().payload["mission"]["routes"][0]["segments"]
    summary = ugcs_route_summary_segments.summarize_route_segments(
        segments,
        coordinate_unit="auto",
    )
    pattern = ugcs_route_segment_values.normalize_route_segment(
        segments[1],
        segment_index=2,
        coordinate_unit="auto",
    )

    assert ugcs_route_segment_values.__all__ == [
        "RouteSegmentValues",
        "normalize_route_segment",
    ]
    assert ugcs_route_summary_segments.__all__ == [
        "RouteSegmentSummary",
        "summarize_route_segments",
    ]
    assert ugcs_route_summary_rows.__all__ == ["route_summary_rows"]
    assert {
        "_actions",
        "_action_type_counts",
        "_altitude_types",
        "_pattern_parameters",
        "_pattern_type_counts",
        "_segment_actions",
        "_segment_parameter_values",
        "_segment_type_counts",
        "_waypoints",
    }.isdisjoint(vars(ugcs_route_summary_rows))
    assert summary.segment_count == 2
    assert summary.waypoint_count == 1
    assert summary.polygon_count == 1
    assert summary.pattern_type_counts == {"Photogrammetry": 1}
    assert summary.action_type_counts == {
        "CameraTrigger": 1,
        "CameraSeriesByDistance": 1,
    }
    assert summary.cameras == ("DJI Mavic 3 (Multispectral)",)
    assert len(summary.waypoints) == 1
    assert len(summary.segment_actions) == 2
    assert pattern.segment_type == "Photogrammetry"
    assert pattern.has_polygon is True
    assert pattern.camera == "DJI Mavic 3 (Multispectral)"
    assert pattern.altitude_types == ("SMART_AGL", "AGL", "AGL", "AGL")
    assert pattern.pattern_parameters is not None
    assert pattern.waypoint is None


def test_route_segment_normalizer_owns_coordinate_validation() -> None:
    """Keep invalid coordinate modes at the single-segment normalization boundary."""

    with pytest.raises(ValueError, match="Unsupported coordinate unit: yards"):
        ugcs_route_segment_values.normalize_route_segment(
            {"type": "Photogrammetry"},
            segment_index=1,
            coordinate_unit="yards",
        )

    summary_source = Path(ugcs_route_summary_segments.__file__).read_text(encoding="utf-8")
    assert "coerce_route_point" not in summary_source
    assert "clean_actions" not in summary_source
    assert "clean_mapping" not in summary_source


def test_route_summary_rows_capture_route_parameters_and_kml_link() -> None:
    """Summaries preserve route, vehicle, waypoint, action, and pattern metadata."""

    rows = route_summary_rows(
        _source(),
        block_polygons={
            "H4": [
                [
                    (-122.41, 38.49),
                    (-122.39, 38.49),
                    (-122.39, 38.51),
                    (-122.41, 38.51),
                ]
            ]
        },
    )

    assert len(rows) == 1
    row = rows[0]
    assert row["route_name"] == "H4 Stills"
    assert row["mission_created_at"] == "2026-01-01T00:00:00Z"
    assert row["route_kml"] == "Mission of 1_7_2026 12-11 PM/H4 Stills.kml"
    assert row["blocks_covered"] == "H4"
    assert row["vehicle_profile"] == "DJI Mavic 3 Multispectral"
    assert row["vehicle_type"] == "MULTICOPTER"
    assert row["pattern_types"] == "Photogrammetry:1"
    assert row["action_types"] == "CameraSeriesByDistance:1; CameraTrigger:1"
    assert row["cameras"] == "DJI Mavic 3 (Multispectral)"
    assert row["altitude_types"] == "AGL; SMART_AGL"
    assert row["waypoint_count"] == "1"
    assert row["polygon_count"] == "1"
    assert (
        json.loads(row["pattern_parameters_json"])[0]["parameters"]["overlapForward"] == "85"
    )
    assert json.loads(row["waypoints_json"])[0]["actions"][0]["type"] == "CameraTrigger"


def test_export_route_summaries_writes_per_source_csv_and_manifest(tmp_path: Path) -> None:
    """Each UgCS source gets a route-summary CSV beside its route KML folder."""

    ignored = SourcePayload(
        name="manifest.json",
        uri="s3://bucket/ugcs/kml/manifest.json",
        payload={"route_count": 1},
    )
    manifest = export_route_summaries([_source(), ignored], tmp_path)

    csv_path = tmp_path / "Mission of 1_7_2026 12-11 PM" / "route-summary.csv"
    assert manifest["source_count"] == 1
    assert manifest["csv_file_count"] == 1
    assert manifest["route_count"] == 1
    assert csv_path.exists()
    with csv_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["route_name"] == "H4 Stills"
    assert (
        json.loads((tmp_path / "route-summary-manifest.json").read_text())["sources"][0][
            "csv_file"
        ]
        == "Mission of 1_7_2026 12-11 PM/route-summary.csv"
    )
