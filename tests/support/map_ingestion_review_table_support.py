"""Shared report fixtures for unsorted review-table tests.

The row/rendering and artifact/decision suites use the same compact payloads so their
assertions cover one stable report shape without duplicating nested metadata fixtures.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from ingestion.review.table.artifacts import write_unsorted_review_table_artifacts
from typing import Any


def review_report() -> dict[str, Any]:
    """Return a compact report with one review row and one ready row."""

    return {
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_unsorted"},
        "review_queue": [
            {
                "set_id": "i360-review",
                "priority": "normal",
                "categories": ["missing_gps", "block_assignment_pending"],
                "reasons": ["no GPS sidecar or embedded media points were parsed"],
            }
        ],
        "sets": [
            {
                "set_id": "i360-review",
                "relative_set_path": "I360/DCIM/Camera01/20260107_120100_022",
                "classification": {"asset_class": "i360_row_video"},
                "sorting_candidate": {
                    "status": "needs_review",
                    "destination_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/_review/",
                    "reasons": ["block assignment requires GPS/GIS classification"],
                },
                "files": [
                    {
                        "filename_metadata": {
                            "date_token": "20260107",
                            "time_token": "120100",
                        },
                        "media_kind": "video",
                        "role": "media",
                    }
                ],
                "extracted_metadata": {
                    "source": "i360",
                    "media_kind_counts": {"video": 1},
                    "sidecar_gps_summary": {"point_count": 0},
                    "embedded_gps_summary": {"point_count": 0},
                },
            },
            {
                "set_id": "m3m-ready",
                "relative_set_path": "M3M/DJI_202603251450_001",
                "classification": {"asset_class": "drone_multispectral"},
                "files": [
                    {
                        "filename_metadata": {
                            "date_token": "20260325",
                            "time_token": "145000",
                        },
                        "media_kind": "raster",
                        "role": "media",
                    },
                    {
                        "filename_metadata": {
                            "date_token": "20260325",
                            "time_token": "145030",
                        },
                        "media_kind": "raster",
                        "role": "media",
                    },
                ],
                "sorting_candidate": {
                    "status": "ready",
                    "block_id": "H4",
                    "destination_uri": (
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "reasons": [],
                },
                "extracted_metadata": {
                    "source": "m3m",
                    "media_kind_counts": {"raster": 2},
                    "spatial_assignment": {
                        "block_id": "H4",
                        "suggested_block_id": "H4",
                        "assignment_confidence": "high",
                        "best_fit": {
                            "block_id": "H4",
                            "boundary_type": "vineyard_block",
                            "confidence": "high",
                            "identity_confidence": "high",
                            "identity_percent": 100.0,
                            "coverage_completeness": "complete",
                            "coverage_percent": 100.0,
                        },
                        "block_counts": {"H4": 3},
                    },
                    "sidecar_gps_summary": {
                        "first_point": [-122.4001, 38.5001],
                        "last_point": [-122.4003, 38.5003],
                        "point_count": 3,
                        "points": [
                            [-122.4001, 38.5001],
                            [-122.4002, 38.5002],
                            [-122.4003, 38.5003],
                        ],
                    },
                    "embedded_gps_summary": {"point_count": 0},
                    "altitude_summary": {
                        "altitude_count": 3,
                        "altitude_source": "sidecar_gps",
                        "average_altitude_m": 32.456,
                    },
                    "capture_geometry": {"geometry_source": "sidecar_gps"},
                },
            },
        ],
    }


def split_payload_report(
    *,
    set_id: str,
    source: str,
    relative_set_path: str,
    sections: list[str],
) -> dict[str, Any]:
    """Return a compact report with a stale split-candidate payload."""

    block_counts = {block: sections.count(block) for block in sorted(set(sections))}
    return {
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_unsorted"},
        "review_queue": [
            {
                "set_id": set_id,
                "priority": "high",
                "categories": ["ambiguous_block_assignment"],
                "reasons": ["GPS points intersect multiple blocks"],
            }
        ],
        "sets": [
            {
                "set_id": set_id,
                "relative_set_path": relative_set_path,
                "classification": {"asset_class": "drone_multispectral"},
                "sorting_candidate": {
                    "status": "needs_review",
                    "destination_uri": (
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/_review/2026-06-01/m3m/DJI_001/"
                    ),
                    "reasons": ["GPS points intersect multiple blocks"],
                },
                "files": [],
                "extracted_metadata": {
                    "source": source,
                    "media_kind_counts": {"raster": len(sections)},
                    "spatial_assignment": {
                        "assignment_confidence": "needs_review",
                        "assignment_method": "multi_block_gps_intersection",
                        "block_counts": block_counts,
                        "best_fit": {
                            "block_id": sections[0],
                            "boundary_type": "vineyard_block",
                            "confidence": "low",
                            "coverage_percent": 50.0,
                        },
                    },
                    "split_candidate": {
                        "action": "split_block",
                        "blocks": sorted(block_counts),
                        "block_counts": block_counts,
                        "candidate": True,
                        "message": "ordered GPS evidence forms split sections",
                        "point_count": len(sections),
                        "section_count": len(sections),
                        "sections": [
                            {"block_id": block, "point_count": 1} for block in sections
                        ],
                    },
                },
            }
        ],
    }


def duplicate_ready_report() -> dict[str, Any]:
    """Return the base report with one ready set duplicated under the same accepted block."""

    report = copy.deepcopy(review_report())
    duplicate = copy.deepcopy(report["sets"][1])
    duplicate["relative_set_path"] = "M3M/DJI_202603251450_002"
    report["sets"].append(duplicate)
    return report


def artifact_markdown(
    report: dict[str, Any], directory: Path, *, preview: bool = False
) -> str:
    """Render a complete artifact set and read its saved Markdown or compact preview."""
    source = directory / "source.json"
    source.write_text(json.dumps(report))
    result = write_unsorted_review_table_artifacts(source, directory / "review")
    return result["preview"] if preview else Path(result["markdown_path"]).read_text()
