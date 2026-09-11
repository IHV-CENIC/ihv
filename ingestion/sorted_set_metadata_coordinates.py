"""Build coordinate evidence summaries for sorted-media set metadata."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def coordinate_summary(
    files: Sequence[Mapping[str, Any]],
    capture_geometry: Mapping[str, Any] | None,
    spatial_assignment: Mapping[str, Any] | None,
    *,
    sidecar_summary: Mapping[str, Any],
    embedded_summary: Mapping[str, Any],
    altitude_summary: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build set-level coordinate details from sidecar and embedded evidence.

    Args:
        files: Sorted set file records containing GPS metadata fields.
        capture_geometry: Combined point or path geometry, when available.
        spatial_assignment: Block-assignment payload, when boundaries were configured.
        sidecar_summary: Aggregate sidecar GPS summary.
        embedded_summary: Aggregate embedded GPS summary.
        altitude_summary: Optional set-level altitude summary.

    Returns:
        Coordinate counts, evidence records, geometry details, and assignment fields.
    """

    evidence_files = gps_evidence_files(files)
    summary: dict[str, Any] = {
        "point_count": int((capture_geometry or {}).get("point_count") or 0),
        "source_point_counts": {
            "embedded_gps": int(embedded_summary.get("point_count") or 0),
            "sidecar_gps": int(sidecar_summary.get("point_count") or 0),
        },
        "source_file_counts": {
            "embedded_gps": int(embedded_summary.get("media_file_count") or 0),
            "sidecar_gps": int(sidecar_summary.get("sidecar_file_count") or 0),
        },
        "files_with_gps_count": sum(
            1 for item in evidence_files if int(item.get("point_count") or 0) > 0
        ),
        "evidence_files": evidence_files,
    }
    if altitude_summary:
        summary["altitude_summary"] = dict(altitude_summary)
    if capture_geometry:
        for key in ("bbox", "geometry_source", "sources"):
            if key in capture_geometry:
                summary[key] = capture_geometry[key]
        if isinstance(capture_geometry.get("capture_path"), Mapping):
            summary["geometry_type"] = "line"
        elif isinstance(capture_geometry.get("point"), Mapping):
            summary["geometry_type"] = "point"
    if spatial_assignment:
        for key in (
            "assignment_confidence",
            "assignment_method",
            "block_counts",
            "block_id",
            "ignored_block_counts",
            "ignored_block_outlier_threshold_ratio",
            "nearest_block",
            "nearest_block_distance_m",
            "suggested_block_id",
            "unmatched_point_count",
        ):
            if key in spatial_assignment:
                summary[key] = spatial_assignment[key]
    return summary


def gps_evidence_files(files: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return per-file coordinate evidence details for one sorted set.

    Args:
        files: Sorted set file records containing sidecar or embedded GPS metadata.

    Returns:
        One evidence record for each GPS metadata payload attached to a file.
    """

    evidence: list[dict[str, Any]] = []
    for item in files:
        for metadata_key, source in (
            ("sidecar_gps_metadata", "sidecar_gps"),
            ("embedded_gps_metadata", "embedded_gps"),
        ):
            metadata = item.get(metadata_key)
            if not isinstance(metadata, Mapping):
                continue
            evidence.append(
                {
                    "extension": item.get("extension"),
                    "file_name": item.get("file_name"),
                    "first_point": metadata.get("first_point"),
                    "last_point": metadata.get("last_point"),
                    "media_kind": item.get("media_kind"),
                    "point_count": int(metadata.get("point_count") or 0),
                    "relative_path": item.get("relative_path"),
                    "source": source,
                }
            )
    return evidence


__all__ = ["coordinate_summary", "gps_evidence_files"]
