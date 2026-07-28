"""Tests for derivative-generation planning reports."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from map.ingestion import derivative_generator
import map.ingestion.derivative_planning as derivative_planning
from map.ingestion.cli import main as ingestion_main
from map.ingestion.derivative_planning import plan_derivatives_for_report


def test_derivative_generator_exposes_only_the_report_builder() -> None:
    """Keep JSON persistence on the shared CLI and Dagster writer owners."""

    assert "write_derivative_generation_report" not in derivative_generator.__dict__
    assert set(derivative_generator.__all__) == {"build_derivative_generation_report"}


def test_derivative_planner_keeps_per_set_source_facts_in_one_context() -> None:
    """Avoid restoring per-product candidate, source, and class lookup helpers."""

    source = Path(derivative_planning.__file__).read_text(encoding="utf-8")

    assert not hasattr(derivative_planning, "_source_prefix")
    assert not hasattr(derivative_planning, "_source_uri")
    assert not hasattr(derivative_planning, "_asset_class")
    assert "class _DerivativeSource" in source


def test_derivative_plan_covers_supported_media_products() -> None:
    """Ready organized sets produce deterministic derivative job plans."""

    report = plan_derivatives_for_report(_organized_report())
    jobs_by_product = {
        (job["set_id"], job["product_name"]): job for job in report["derivative_jobs"]
    }

    assert report["summary"]["derivative_generation"] == {
        "by_product_type": {
            "cog": 1,
            "frame_samples": 1,
            "ndvi_cog": 1,
            "odm_outputs": 1,
            "panorama": 1,
            "proxy_video": 1,
            "thumbnail": 2,
        },
        "by_required_tool": {
            "ffmpeg": 4,
            "gdal": 2,
            "i360_media_sdk": 1,
            "opendronemap": 1,
        },
        "by_skip_reason": {"sorting_candidate_not_ready": 1},
        "planned_product_count": 8,
        "planned_set_count": 2,
        "set_count": 3,
        "skipped_set_count": 1,
    }
    assert jobs_by_product[("m3m-2026-03-25-dji-001", "cog")]["destination_prefix"] == (
        "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/derivatives/cog/"
    )
    assert (
        jobs_by_product[("i360-2026-01-07-vid-022", "panorama")]["required_tool"]
        == "i360_media_sdk"
    )
    i360_job = jobs_by_product[("i360-2026-01-07-vid-022", "panorama")]
    assert i360_job["processing_contract"] == {
        "adapter": "ihv-i360-media-sdk-stitch",
        "bitrate_policy": "source_bitrate",
        "encoding": "h265",
        "execution_stages": ["source-download", "media-sdk-stitch", "publish"],
        "media_sdk_api": {
            "encoding": "EnableH265Encoder",
            "input": "SetInputPath",
            "output": "SetOutputPath",
            "output_size": "SetOutputSize",
            "stabilization": "EnableFlowState",
            "stitch_type": "SetStitchType",
        },
        "metadata_policy": "preserve_gps_and_gyro_on_stitched_mp4",
        "projection": "equirectangular",
        "segment_merge": "ffmpeg_concat_copy",
        "source_file_globs": ["*.insv", "*.INSV"],
        "source_grouping": "pair_common_00_10_insv_tracks",
        "stabilization": "flowstate",
        "stitch_type": "aiflow",
    }
    assert i360_job["outputs"][0] == {
        "content_type": "video/mp4",
        "key": (
            "IHV/SORTED/BLOCKS/H4/2026-01-07/i360/"
            "20260107_120100_022/derivatives/panorama/stabilized.mp4"
        ),
        "relative_path": "stabilized.mp4",
        "role": "stitched_video",
        "uri": (
            "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-07/i360/"
            "20260107_120100_022/derivatives/panorama/stabilized.mp4"
        ),
    }
    m3m_metadata = report["sets"][0]["extracted_metadata"]
    assert m3m_metadata["derivative_generation"]["planned_product_count"] == 4
    assert m3m_metadata["derivative_generation"]["vegetation_index_product_count"] == 1
    assert m3m_metadata["vegetation_index_products"] == [
        {
            "destination_prefix": (
                "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/derivatives/ndvi-cog/"
            ),
            "destination_uri": (
                "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/"
                "DJI_202603251450_001/derivatives/ndvi-cog/"
            ),
            "job_id": "m3m-2026-03-25-dji-001::ndvi-cog",
            "product_name": "ndvi-cog",
            "product_type": "ndvi_cog",
            "required_tool": "gdal",
            "source_asset_class": "drone_multispectral",
            "source_prefix": ("IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"),
            "source_set_id": "m3m-2026-03-25-dji-001",
            "source_uri": (
                "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
            ),
            "status": "planned",
        }
    ]


def test_cli_derivative_plan_writes_report(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
) -> None:
    """The CLI writes a derivative-generation report without executing jobs."""

    report_path = tmp_path / "organized.json"
    output_path = tmp_path / "derivatives.json"
    report_path.write_text(json.dumps(_organized_report()), encoding="utf-8")

    assert (
        ingestion_main(
            [
                "derivative-plan",
                "--report",
                str(report_path),
                "--output",
                str(output_path),
            ]
        )
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    report = json.loads(output_path.read_text(encoding="utf-8"))
    assert response["output"] == str(output_path)
    assert response["summary"]["derivative_generation"]["planned_product_count"] == 8
    assert report["derivative_jobs"][0]["status"] == "planned"


def _organized_report() -> dict[str, object]:
    return {
        "schema_version": 1,
        "source": {
            "bucket": "ihv-cenic",
            "prefix": "IHV_UPLOAD/_unsorted",
            "uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
        },
        "summary": {"set_count": 3},
        "sets": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "relative_set_path": "M3M/DJI_202603251450_001",
                "classification": {
                    "asset_class": "drone_multispectral",
                    "confidence": "high",
                    "modality": "multispectral",
                    "reasons": [],
                },
                "sorting_candidate": {
                    "block_id": "H4",
                    "capture_date": "2026-03-25",
                    "destination_prefix": (
                        "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "destination_uri": (
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "set_name": "DJI_202603251450_001",
                    "source": "m3m",
                    "status": "ready",
                },
                "extracted_metadata": {
                    "asset_organization": {
                        "destination_prefix": (
                            "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                        ),
                        "layout": "IHV/SORTED/BLOCKS",
                    },
                },
            },
            {
                "set_id": "i360-2026-01-07-vid-022",
                "relative_set_path": "I360/DCIM/Camera01/20260107_120100_022",
                "classification": {
                    "asset_class": "i360_row_video",
                    "confidence": "high",
                    "modality": "i360",
                    "reasons": [],
                },
                "sorting_candidate": {
                    "block_id": "H4",
                    "capture_date": "2026-01-07",
                    "destination_prefix": (
                        "IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/"
                    ),
                    "destination_uri": (
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/"
                    ),
                    "set_name": "20260107_120100_022",
                    "source": "i360",
                    "status": "ready",
                },
                "extracted_metadata": {},
            },
            {
                "set_id": "unknown-2026-01-08",
                "relative_set_path": "UNKNOWN/20260108",
                "classification": {
                    "asset_class": "drone_rgb_image",
                    "confidence": "needs_review",
                    "modality": "rgb",
                    "reasons": [],
                },
                "sorting_candidate": {
                    "reasons": ["block assignment requires GPS/GIS classification"],
                    "status": "needs_review",
                },
                "extracted_metadata": {},
            },
        ],
    }
