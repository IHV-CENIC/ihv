"""Define derivative-product policy and build deterministic planned Job rows.

The report planner owns set eligibility, source extraction, report updates, and summaries.
This module owns the supported asset-class product catalog plus modality-specific payloads such
as the I360 MediaSDK output and processing contracts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from map.ingestion.prefixes import append_prefix_tail
from scripts.s3_uri import s3_uri


@dataclass(frozen=True)
class DerivativeSource:
    """Hold immutable source facts shared by every planned derivative product.

    Attributes:
        asset_class: Normalized source media class used to select derivative rules.
        set_id: Stable report identifier embedded in every product Job ID.
        source_prefix: Canonical source S3 prefix for derivative input.
        source_uri: Canonical source S3 URI recorded on each planned product row.
    """

    asset_class: str
    set_id: str
    source_prefix: str
    source_uri: str


@dataclass(frozen=True)
class _DerivativeProductRule:
    """Describe one derivative product generated for a source media-set class."""

    product_name: str
    product_type: str
    required_tool: str


_DERIVATIVE_RULES: dict[str, tuple[_DerivativeProductRule, ...]] = {
    "drone_multispectral": (
        _DerivativeProductRule("cog", "cog", "gdal"),
        _DerivativeProductRule("ndvi-cog", "ndvi_cog", "gdal"),
        _DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        _DerivativeProductRule("odm", "odm_outputs", "opendronemap"),
    ),
    "drone_rgb_image": (
        _DerivativeProductRule("cog", "cog", "gdal"),
        _DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        _DerivativeProductRule("odm", "odm_outputs", "opendronemap"),
    ),
    "drone_rgb_video": (
        _DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        _DerivativeProductRule("frame-samples", "frame_samples", "ffmpeg"),
        _DerivativeProductRule("proxy-video", "proxy_video", "ffmpeg"),
    ),
    "i360_row_video": (
        _DerivativeProductRule("panorama", "panorama", "i360_media_sdk"),
        _DerivativeProductRule("thumbnail", "thumbnail", "ffmpeg"),
        _DerivativeProductRule("frame-samples", "frame_samples", "ffmpeg"),
        _DerivativeProductRule("proxy-video", "proxy_video", "ffmpeg"),
    ),
}


def build_derivative_jobs(
    source: DerivativeSource,
    *,
    bucket: str,
) -> list[dict[str, Any]]:
    """Build planned derivative Job rows for one supported source class.

    Args:
        source: Canonical source identity shared by every planned product.
        bucket: S3 bucket that owns source and destination objects.

    Returns:
        Deterministic Job rows in product-policy order. Unsupported source classes return an
        empty list.
    """

    return [
        _build_job(source, rule, bucket=bucket)
        for rule in _DERIVATIVE_RULES.get(source.asset_class, ())
    ]


def _build_job(
    source: DerivativeSource,
    rule: _DerivativeProductRule,
    *,
    bucket: str,
) -> dict[str, Any]:
    """Build one planned derivative Job row for a source and product rule."""

    destination_prefix = append_prefix_tail(
        source.source_prefix,
        "derivatives",
        rule.product_name,
    )
    job: dict[str, Any] = {
        "destination_prefix": destination_prefix,
        "destination_uri": s3_uri(bucket, destination_prefix),
        "job_id": f"{source.set_id}::{rule.product_name}",
        "product_name": rule.product_name,
        "product_type": rule.product_type,
        "required_tool": rule.required_tool,
        "set_id": source.set_id,
        "source_asset_class": source.asset_class,
        "source_prefix": source.source_prefix,
        "source_uri": source.source_uri,
        "status": "planned",
    }
    if source.asset_class == "i360_row_video" and rule.product_name == "panorama":
        job["outputs"] = _i360_stitch_outputs(destination_prefix, bucket=bucket)
        job["processing_contract"] = _i360_stitch_contract()
    return job


def _i360_stitch_outputs(destination_prefix: str, *, bucket: str) -> list[dict[str, str]]:
    """Return the expected published files for one stitched I360 panorama Job."""

    return [
        _output(
            destination_prefix,
            "stabilized.mp4",
            bucket=bucket,
            role="stitched_video",
            content_type="video/mp4",
        ),
        _output(
            destination_prefix,
            "metadata/stabilized.ffprobe.json",
            bucket=bucket,
            role="ffprobe_metadata",
            content_type="application/json",
        ),
        _output(
            destination_prefix,
            "metadata/stabilized.exiftool.json",
            bucket=bucket,
            role="exiftool_metadata",
            content_type="application/json",
        ),
        _output(
            destination_prefix,
            "metadata/stabilized.validation.json",
            bucket=bucket,
            role="validation_manifest",
            content_type="application/json",
        ),
    ]


def _output(
    destination_prefix: str,
    relative_path: str,
    *,
    bucket: str,
    role: str,
    content_type: str,
) -> dict[str, str]:
    """Build one derivative output location row."""

    key = f"{destination_prefix}{relative_path}"
    return {
        "content_type": content_type,
        "key": key,
        "relative_path": relative_path,
        "role": role,
        "uri": s3_uri(bucket, key),
    }


def _i360_stitch_contract() -> dict[str, object]:
    """Return the processor contract for MediaSDK-backed I360 stitching."""

    return {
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


__all__ = ["DerivativeSource", "build_derivative_jobs"]
