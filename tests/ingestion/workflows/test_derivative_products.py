"""Protect product policy through complete derivative planning operations."""

from __future__ import annotations

from pathlib import Path

import ingestion.workflows.derivative_planning as derivative_planning
from ingestion.workflows.derivative_planning import plan_derivatives_for_report


def test_i360_product_policy_builds_media_sdk_contract_and_outputs() -> None:
    """The direct product owner enriches only the I360 panorama Job."""

    jobs = _plan_products("i360_row_video")["derivative_jobs"]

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
            "IHV/PUBLISHED/BLOCKS/H4/2026-01-07/i360/"
            "20260107_120100_022/derivatives/panorama/stabilized.mp4"
        ),
        "relative_path": "stabilized.mp4",
        "role": "stitched_video",
        "uri": (
            "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-01-07/i360/"
            "20260107_120100_022/derivatives/panorama/stabilized.mp4"
        ),
    }
    assert all("processing_contract" not in job for job in jobs[1:])
    assert all("outputs" not in job for job in jobs[1:])


def test_i360_panorama_carries_the_source_size_of_its_set() -> None:
    """The stitch Job sizes its reservation from the set's total source bytes."""

    sized = _plan_products("i360_row_video", total_size="80007520")["derivative_jobs"]
    unsized = _plan_products("i360_row_video")["derivative_jobs"]

    assert sized[0]["source_total_size"] == 80007520
    assert all("source_total_size" not in job for job in sized[1:])
    assert "source_total_size" not in unsized[0]


def test_unsupported_source_class_has_no_derivative_product_policy() -> None:
    """Unsupported asset classes produce no planned Job rows."""

    report = _plan_products("unknown")

    assert report["derivative_jobs"] == []
    assert report["summary"]["derivative_generation"]["by_skip_reason"] == {
        "unsupported_asset_class": 1
    }


def test_derivative_planner_owns_complete_product_policy() -> None:
    """Keep intermediate source facts and product policy private to complete planning."""

    assert derivative_planning.__all__ == [
        "build_derivative_generation_report",
        "plan_derivatives_for_report",
    ]
    assert not hasattr(derivative_planning, "DerivativeSource")
    assert not hasattr(derivative_planning, "build_derivative_jobs")
    assert not Path("ingestion/derivative_products.py").exists()
    assert not Path("ingestion/derivative_generator.py").exists()


def _plan_products(asset_class: str, *, total_size: str | None = None) -> dict:
    """Exercise product selection through a complete ready-set report."""

    prefix = "IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/"
    media_set: dict[str, object] = {
        "set_id": "i360-2026-01-07-vid-022",
        "asset_class": asset_class,
        "sorting_candidate": {
            "status": "ready",
            "destination_prefix": prefix,
            "destination_uri": "s3://ihv-cenic/" + prefix,
        },
    }
    if total_size is not None:
        media_set["total_size"] = total_size
    return plan_derivatives_for_report(
        {"source": {"bucket": "ihv-cenic"}, "sets": [media_set]}
    )
