"""Build and attach sorted-media embedded-GPS metadata payloads."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.embedded_gps import (
    VIDEO_EXTENSIONS as _VIDEO_EXTENSIONS,
    embedded_gps_summary as _build_embedded_gps_summary,
    media_supports_embedded_gps as _media_supports_embedded_gps,
    normalize_embedded_gps_result as _normalize_embedded_gps_result,
)


def mark_sorted_embedded_gps_skipped_for_sidecars(
    files: Sequence[dict[str, Any]],
    *,
    sample_every: int,
) -> None:
    """Record why embedded GPS extraction was skipped for a sidecar-backed set.

    Args:
        files: Sorted media records to annotate in place.
        sample_every: Video GPS sampling interval preserved in skip metadata.
    """
    reason = "skipped embedded GPS extraction because sidecar GPS points are authoritative"
    for item in files:
        extension = str(item.get("extension") or "")
        if item.get("role") != "media" or not _media_supports_embedded_gps(extension):
            continue
        is_video = extension.lower() in _VIDEO_EXTENSIONS
        item["embedded_gps_metadata"] = {
            **_build_embedded_gps_summary([], parsed=False, reason=reason),
            "media_type": "video" if is_video else "image",
            "sample_every": sample_every if is_video else 1,
        }


def attach_sorted_embedded_gps_metadata(
    group: Sequence[dict[str, Any]],
    metadata: Mapping[str, Any],
) -> None:
    """Attach representative metadata and reuse annotations to one file group.

    Args:
        group: Records sharing one embedded-GPS extraction reuse key.
        metadata: Representative metadata payload to attach in place.
    """
    representative = group[0]
    representative["embedded_gps_metadata"] = dict(metadata)
    for item in group[1:]:
        item["embedded_gps_metadata"] = {
            **metadata,
            "reuse_reason": "reused embedded GPS extraction from same M3M capture",
            "reused_from_key": representative["key"],
        }


def build_skipped_sorted_embedded_gps_metadata(
    item: Mapping[str, Any],
    *,
    max_media_bytes: int,
    sample_every: int,
) -> dict[str, Any] | None:
    """Return skip metadata when a media record is too large for extraction.

    Args:
        item: Sorted media record being considered.
        max_media_bytes: Maximum media size allowed for extraction, or ``0`` for no limit.
        sample_every: Video GPS sampling interval preserved in the payload.

    Returns:
        A skip payload when the size limit applies, otherwise ``None``.
    """
    size = int(item.get("size") or 0)
    if max_media_bytes <= 0 or size <= max_media_bytes:
        return None
    return {
        **_build_embedded_gps_summary(
            [],
            parsed=False,
            reason=(
                "skipped embedded GPS extraction because media size exceeds "
                "max_embedded_gps_media_bytes"
            ),
        ),
        **_sorted_embedded_gps_media_metadata(item, sample_every=sample_every),
    }


def build_sorted_embedded_gps_metadata_from_points(
    item: Mapping[str, Any],
    result: Any,
    *,
    sample_every: int,
) -> dict[str, Any]:
    """Build embedded GPS metadata for extracted points from one media item.

    Args:
        item: Sorted media record associated with the extracted result.
        result: Loader result containing normalized GPS points and altitudes.
        sample_every: Video GPS sampling interval preserved in the payload.

    Returns:
        JSON-compatible embedded-GPS metadata for the media record.
    """
    payload = _normalize_embedded_gps_result(result)
    points = payload["points"]
    altitudes = payload["altitudes"]
    altitude_samples = payload["altitude_samples"]
    return {
        **_build_embedded_gps_summary(
            points,
            parsed=True,
            reason=None if points or altitudes else "no embedded GPS points extracted",
            altitudes=altitudes,
            altitude_samples=altitude_samples,
        ),
        **_sorted_embedded_gps_media_metadata(item, sample_every=sample_every),
    }


def _sorted_embedded_gps_media_metadata(
    item: Mapping[str, Any],
    *,
    sample_every: int,
) -> dict[str, Any]:
    """Return media-type fields for embedded GPS metadata."""
    extension = str(item.get("extension") or "")
    is_video = extension.lower() in _VIDEO_EXTENSIONS
    return {
        "media_type": "video" if is_video else "image",
        "sample_every": sample_every if is_video else 1,
    }


__all__ = [
    "attach_sorted_embedded_gps_metadata",
    "build_skipped_sorted_embedded_gps_metadata",
    "build_sorted_embedded_gps_metadata_from_points",
    "mark_sorted_embedded_gps_skipped_for_sidecars",
]
