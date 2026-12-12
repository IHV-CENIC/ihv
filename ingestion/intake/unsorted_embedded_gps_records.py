"""Own embedded-GPS eligibility and unsorted file-record metadata.

Cache I/O, extraction limits, and single/batch loader dispatch belong to
``unsorted_embedded_gps``. This module owns only record selection and canonical metadata
projection for extracted, oversized, and sidecar-satisfied media.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ingestion.media.gps_evidence import embedded as _embedded_gps


def eligible_embedded_gps_media(
    files: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return media records whose extension supports embedded-GPS extraction.

    Args:
        files: Mutable file records from one grouped unsorted set.

    Returns:
        Eligible records in their existing stable order.
    """

    return [
        item
        for item in files
        if item.get("role") == "media"
        and _embedded_gps.media_supports_embedded_gps(str(item.get("extension") or ""))
    ]


def extracted_embedded_gps_metadata(
    result: Any,
    *,
    sample_every: int,
) -> dict[str, Any]:
    """Build canonical file-record metadata from one loader result.

    Args:
        result: Raw or already normalized embedded-GPS loader result.
        sample_every: Video sampling cadence used by the extraction.

    Returns:
        Canonical parsed metadata including altitude evidence and cadence.
    """

    payload = _embedded_gps.normalize_embedded_gps_result(result)
    points = payload["points"]
    altitude_samples = payload["altitude_samples"]
    metadata = _embedded_gps.embedded_gps_summary(
        points,
        parsed=True,
        reason=None if points or altitude_samples else "no embedded GPS points extracted",
        altitude_samples=altitude_samples,
    )
    for field in (
        "camera_make",
        "camera_model",
        "capture_datetime",
        "capture_datetime_source",
        "duration_seconds",
        "gps_samples",
    ):
        if payload.get(field):
            metadata[field] = payload[field]
    return _with_sample_every(metadata, sample_every)


def oversized_embedded_gps_metadata(*, sample_every: int) -> dict[str, Any]:
    """Build metadata explaining a configured media-size extraction skip.

    Args:
        sample_every: Video sampling cadence retained with every result shape.

    Returns:
        Canonical unparsed metadata for an oversized media record.
    """

    metadata = _embedded_gps.embedded_gps_summary(
        [],
        parsed=False,
        reason=(
            "skipped embedded GPS extraction because media size exceeds "
            "max_embedded_gps_media_bytes"
        ),
    )
    return _with_sample_every(metadata, sample_every)


def mark_embedded_gps_skipped_for_sidecars(
    files: Sequence[dict[str, Any]],
    *,
    sample_every: int = 1,
) -> None:
    """Annotate eligible media when sidecar GPS made extraction unnecessary.

    Args:
        files: Mutable file records from one grouped unsorted set.
        sample_every: Video sampling cadence retained with every result shape.
    """

    for item in eligible_embedded_gps_media(files):
        metadata = _embedded_gps.embedded_gps_summary(
            [],
            parsed=False,
            reason="skipped embedded GPS extraction because sidecar GPS points were parsed",
        )
        item["embedded_gps_metadata"] = _with_sample_every(metadata, sample_every)


def _with_sample_every(metadata: dict[str, Any], sample_every: int) -> dict[str, Any]:
    """Record extraction cadence on one newly built metadata payload."""

    metadata["sample_every"] = sample_every
    return metadata


__all__ = [
    "eligible_embedded_gps_media",
    "extracted_embedded_gps_metadata",
    "mark_embedded_gps_skipped_for_sidecars",
    "oversized_embedded_gps_metadata",
]
