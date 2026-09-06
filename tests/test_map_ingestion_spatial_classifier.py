"""Tests for standalone spatial classification of intake reports."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from map.ingestion import spatial_classifier
from map.ingestion.cli import main as ingestion_main
from map.ingestion.spatial_boundary_source import POSTGIS_BOUNDARY_SOURCE
from map.ingestion.spatial_classifier import classify_unsorted_report_spatially
from map.ingestion.spatial_kml import SpatialBoundaryPolygons


def test_spatial_classifier_has_no_report_writer_facade() -> None:
    """Keep report persistence on the shared CLI and Dagster writer owners."""

    assert "write_spatial_classification_report" not in spatial_classifier.__dict__


def test_classify_unsorted_report_spatially_assigns_block_and_route() -> None:
    """Capture geometry can be classified after an intake report has been written."""

    report = classify_unsorted_report_spatially(
        _intake_report(),
        SpatialBoundaryPolygons.vineyard_only(_h4_polygons()),
        boundary_source="fixture-boundaries.kmz",
    )

    media_set = report["sets"][0]
    assert report["summary"]["by_sorting_status"] == {"ready": 1}
    assert report["summary"]["review_queue"]["review_item_count"] == 0
    assert report["summary"]["spatial_classification"] == {
        "boundary_source": "fixture-boundaries.kmz",
        "by_assignment_confidence": {"medium": 1},
        "by_assignment_method": {"gps_footprint_contains_field_block": 1},
        "classified_set_count": 1,
        "missing_capture_geometry_count": 0,
        "route_count": 1,
        "set_count": 1,
    }
    assert media_set["sorting_candidate"]["status"] == "ready"
    assert media_set["sorting_candidate"]["block_id"] == "H4"
    assert media_set["sorting_candidate"]["destination_prefix"] == (
        "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_001/"
    )
    assignment = media_set["extracted_metadata"]["spatial_assignment"]
    assert assignment["assignment_confidence"] == "medium"
    assert assignment["assignment_method"] == "gps_footprint_contains_field_block"
    assert assignment["block_id"] == "H4"
    assert assignment["boundary_source"] == "fixture-boundaries.kmz"
    assert assignment["point_count"] == 4
    assert assignment["route_id"] == "m3m-2026-03-25-dji-001-capture-path"
    assert assignment["boundary_fit"]["contained_field_blocks"] == ["H4"]
    assert media_set["extracted_metadata"]["spatial_record_candidates"][0]["route_id"] == (
        "m3m-2026-03-25-dji-001-capture-path"
    )


def test_cli_spatial_classify_writes_augmented_report(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The CLI classifies against current PostGIS geometry."""

    report_path = tmp_path / "unsorted-intake.json"
    output_path = tmp_path / "classified.json"
    report_path.write_text(json.dumps(_intake_report()), encoding="utf-8")
    monkeypatch.setattr(
        "map.ingestion.spatial_boundary_source.load_postgis_spatial_boundary_polygons",
        lambda: SpatialBoundaryPolygons.vineyard_only(_h4_polygons()),
    )

    assert (
        ingestion_main(
            [
                "spatial-classify",
                "--report",
                str(report_path),
                "--boundary-source",
                POSTGIS_BOUNDARY_SOURCE,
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


def test_current_spatial_loader_rejects_kmz_reference(tmp_path: Path) -> None:
    """Current-data classification cannot be redirected to a KMZ archive."""

    report_path = tmp_path / "unsorted-intake.json"
    report_path.write_text(json.dumps(_intake_report()), encoding="utf-8")

    with pytest.raises(ValueError, match="explicit KML/KMZ archive function"):
        spatial_classifier.build_spatial_classification_report(
            report_path,
            boundary_source="GIS/archived-boundaries.kmz",
        )


def _intake_report() -> dict[str, object]:
    """Build one unsorted intake report for spatial classification."""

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
                        "IHV/SORTED/BLOCKS/_review/2026-03-25/m3m/DJI_001/"
                    ),
                    "destination_uri": (
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/_review/2026-03-25/m3m/DJI_001/"
                    ),
                    "reasons": ["block assignment requires GPS/GIS classification"],
                    "status": "needs_review",
                },
                "extracted_metadata": {
                    "capture_date": "2026-03-25",
                    "capture_geometry": {
                        "bbox": [-122.412, 38.488, -122.388, 38.512],
                        "capture_path": {
                            "coordinates": [
                                [-122.412, 38.488],
                                [-122.388, 38.488],
                                [-122.388, 38.512],
                                [-122.412, 38.512],
                            ],
                            "type": "LineString",
                        },
                        "geometry_source": "sidecar_gps",
                        "point_count": 4,
                        "sources": ["sidecar_gps"],
                    },
                    "set_name": "DJI_001",
                    "source": "m3m",
                },
            }
        ],
    }


def _h4_polygons() -> dict[str, list[list[tuple[float, float]]]]:
    """Return the single H4 block polygon used across the classifier tests."""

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
    """Return a KML document holding the same H4 block polygon."""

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
