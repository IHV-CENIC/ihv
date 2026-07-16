"""Tests for standalone spatial classification of intake reports."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from map.ingestion import spatial_classifier
from map.ingestion.cli import main as ingestion_main
from map.ingestion.spatial_classifier import classify_unsorted_report_spatially


def test_spatial_classifier_has_no_report_writer_facade() -> None:
    """Keep report persistence on the shared CLI and Dagster writer owners."""

    assert "write_spatial_classification_report" not in spatial_classifier.__dict__


def test_classify_unsorted_report_spatially_assigns_block_and_route() -> None:
    """Capture geometry can be classified after an intake report has been written."""

    report = classify_unsorted_report_spatially(
        _intake_report(),
        _h4_polygons(),
        boundary_source="fixture-boundaries.kmz",
    )

    media_set = report["sets"][0]
    assert report["summary"]["by_sorting_status"] == {"ready": 1}
    assert report["summary"]["review_queue"]["review_item_count"] == 0
    assert report["summary"]["spatial_classification"] == {
        "boundary_source": "fixture-boundaries.kmz",
        "by_assignment_confidence": {"high": 1},
        "by_assignment_method": {"gps_polygon_intersection": 1},
        "classified_set_count": 1,
        "missing_capture_geometry_count": 0,
        "route_count": 1,
        "set_count": 1,
    }
    assert media_set["sorting_candidate"]["status"] == "ready"
    assert media_set["sorting_candidate"]["block_id"] == "H4"
    assert media_set["sorting_candidate"]["destination_prefix"] == (
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-03-25/m3m/DJI_001/"
    )
    assert media_set["extracted_metadata"]["spatial_assignment"] == {
        "assignment_confidence": "high",
        "assignment_method": "gps_polygon_intersection",
        "block_counts": {"H4": 2},
        "block_id": "H4",
        "boundary_source": "fixture-boundaries.kmz",
        "point_count": 2,
        "reasons": [],
        "route_id": "m3m-2026-03-25-dji-001-capture-path",
        "suggested_block_id": "H4",
        "unmatched_point_count": 0,
    }
    assert media_set["extracted_metadata"]["spatial_record_candidates"][0]["route_id"] == (
        "m3m-2026-03-25-dji-001-capture-path"
    )


def test_cli_spatial_classify_writes_augmented_report(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
) -> None:
    """The CLI exposes the spatial classifier as a report-to-report path."""

    report_path = tmp_path / "unsorted-intake.json"
    boundary_path = tmp_path / "H4.kml"
    output_path = tmp_path / "classified.json"
    report_path.write_text(json.dumps(_intake_report()), encoding="utf-8")
    boundary_path.write_text(_h4_kml(), encoding="utf-8")

    assert (
        ingestion_main(
            [
                "spatial-classify",
                "--report",
                str(report_path),
                "--block-kml-dir",
                str(boundary_path),
                "--output",
                str(output_path),
            ]
        )
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    classified = json.loads(output_path.read_text(encoding="utf-8"))
    assert response["output"] == str(output_path)
    assert response["summary"]["spatial_classification"]["classified_set_count"] == 1
    assert classified["sets"][0]["sorting_candidate"]["block_id"] == "H4"


def _intake_report() -> dict[str, object]:
    return {
        "schema_version": 1,
        "source": {
            "bucket": "ihv-cenic",
            "prefix": "IHV_UPLOAD/_unsorted",
            "uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
        },
        "summary": {
            "by_sorting_status": {"needs_review": 1},
            "review_queue": {"review_item_count": 1},
            "set_count": 1,
        },
        "review_queue": [
            {
                "categories": ["block_assignment_pending"],
                "set_id": "m3m-2026-03-25-dji-001",
            }
        ],
        "sets": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "relative_set_path": "M3M/DJI_001",
                "classification": {
                    "asset_class": "drone_multispectral",
                    "confidence": "high",
                    "modality": "multispectral",
                    "reasons": [],
                },
                "sorting_candidate": {
                    "block_id": None,
                    "capture_date": "2026-03-25",
                    "destination_prefix": (
                        "IHV_UPLOAD/_sorted_data/BLOCKS/_review/2026-03-25/m3m/DJI_001/"
                    ),
                    "destination_uri": (
                        "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/_review/"
                        "2026-03-25/m3m/DJI_001/"
                    ),
                    "reasons": ["block assignment requires GPS/GIS classification"],
                    "status": "needs_review",
                },
                "extracted_metadata": {
                    "capture_date": "2026-03-25",
                    "capture_geometry": {
                        "bbox": [-122.4002, 38.5001, -122.4001, 38.5002],
                        "capture_path": {
                            "coordinates": [
                                [-122.4001, 38.5001],
                                [-122.4002, 38.5002],
                            ],
                            "type": "LineString",
                        },
                        "geometry_source": "sidecar_gps",
                        "point_count": 2,
                        "sources": ["sidecar_gps"],
                    },
                    "set_name": "DJI_001",
                    "source": "m3m",
                },
            }
        ],
    }


def _h4_polygons() -> dict[str, list[list[tuple[float, float]]]]:
    return {
        "H4": [
            [
                (-122.41, 38.49),
                (-122.39, 38.49),
                (-122.39, 38.51),
                (-122.41, 38.51),
            ]
        ]
    }


def _h4_kml() -> str:
    return """
    <kml>
      <Document>
        <name>H4.kml</name>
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
    """
