"""Tests for direct derivative-product policy ownership."""

from __future__ import annotations

from pathlib import Path

import map.ingestion.derivative_planning as derivative_planning
import map.ingestion.derivative_products as derivative_products
from map.ingestion.derivative_products import DerivativeSource, build_derivative_jobs


def test_i360_product_policy_builds_media_sdk_contract_and_outputs() -> None:
    """The direct product owner enriches only the I360 panorama Job."""

    jobs = build_derivative_jobs(
        DerivativeSource(
            asset_class="i360_row_video",
            set_id="i360-2026-01-07-vid-022",
            source_prefix=("IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/"),
            source_uri=(
                "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/"
            ),
        ),
        bucket="ihv-cenic",
    )

    assert [job["product_name"] for job in jobs] == [
        "panorama",
        "thumbnail",
        "frame-samples",
        "proxy-video",
    ]
    panorama = jobs[0]
    assert panorama["processing_contract"] == {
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
    assert panorama["outputs"][0] == {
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
    assert all("processing_contract" not in job for job in jobs[1:])
    assert all("outputs" not in job for job in jobs[1:])


def test_unsupported_source_class_has_no_derivative_product_policy() -> None:
    """Unsupported asset classes produce no planned Job rows."""

    source = DerivativeSource(
        asset_class="unknown",
        set_id="unknown-set",
        source_prefix="IHV/SORTED/UNKNOWN/",
        source_uri="s3://ihv-cenic/IHV/SORTED/UNKNOWN/",
    )

    assert build_derivative_jobs(source, bucket="ihv-cenic") == []


def test_derivative_planner_does_not_reexport_product_policy() -> None:
    """Keep product rules and modality payloads on their direct owner."""

    planning_source = Path(derivative_planning.__file__).read_text(encoding="utf-8")
    product_source = Path(derivative_products.__file__).read_text(encoding="utf-8")

    for symbol in (
        "_DERIVATIVE_RULES",
        "_DerivativeProductRule",
        "_i360_stitch_contract",
        "_i360_stitch_outputs",
    ):
        assert symbol not in planning_source
        assert symbol in product_source
    assert set(derivative_planning.__all__) == {"plan_derivatives_for_report"}
    assert set(derivative_products.__all__) == {
        "DerivativeSource",
        "build_derivative_jobs",
    }
