"""Build non-split operator review-table rows from intake-set evidence.

This module owns flattened cells for classification, duplicate context, GPS, timestamps, and
candidate destinations. :mod:`map.ingestion.review_table_rows` owns duplicate-context
lookup, split-row fan-out, ordering, and source-row count annotation.
"""

from __future__ import annotations

from typing import Any as _Any, Mapping as _Mapping, cast as _cast

from map.ingestion.filename_metadata import (
    filename_metadata_timestamp as _filename_metadata_timestamp,
)
from map.ingestion.report_set_duplicates import (
    duplicate_review_row_id as _duplicate_review_row_id,
)
from map.ingestion.report_sets import (
    report_relative_set_path as _report_relative_set_path,
    report_set_id as _report_set_id,
)
from map.ingestion.review_table_cells import compact_json_cell as _compact_json_cell
from map.ingestion.review_table_gps import build_review_gps_cells as _build_review_gps_cells
from map.ingestion.review_table_split_cells import empty_split_cells as _empty_split_cells
from map.ingestion.sorting_candidates import (
    sorting_candidate as _sorting_candidate,
    sorting_candidate_reasons as _sorting_candidate_reasons,
    sorting_candidate_status as _sorting_candidate_status,
)


def build_base_review_row(
    item: _Mapping[str, _Any],
    review_by_set: _Mapping[str, _Mapping[str, _Any]],
    duplicate_context: _Mapping[str, _Any] | None,
) -> dict[str, _Any]:
    """Flatten one intake set into the operator table's non-split row cells.

    Args:
        item: Intake-set record with classification, file, and extracted metadata evidence.
        review_by_set: Review-queue records keyed by their stable set ID.
        duplicate_context: Optional duplicate-set evidence for this particular source-set row.

    Returns:
        One base review row with blank split cells ready for possible split-row expansion.
    """

    set_id = _report_set_id(item)
    review = dict(review_by_set.get(set_id) or {})
    classification = dict(item.get("classification") or {})
    candidate = _sorting_candidate(item)
    metadata = dict(item.get("extracted_metadata") or {})
    spatial = dict(metadata.get("spatial_assignment") or {})
    best_fit = dict(spatial.get("best_fit") or {})
    boundary_fit = dict(spatial.get("boundary_fit") or {})
    combination_candidates = [
        item
        for item in metadata.get("combination_candidates") or []
        if isinstance(item, _Mapping)
    ]
    mixed_candidates = [
        item
        for item in metadata.get("mixed_combination_split_candidates") or []
        if isinstance(item, _Mapping)
    ]
    route_continuations = [
        item
        for item in metadata.get("route_continuation_candidates") or []
        if isinstance(item, _Mapping)
    ]
    sidecar = dict(metadata.get("sidecar_gps_summary") or {})
    embedded = dict(metadata.get("embedded_gps_summary") or {})
    altitude = dict(metadata.get("altitude_summary") or {})
    capture_geometry = dict(metadata.get("capture_geometry") or {})
    first_timestamp, last_timestamp = _set_timestamp_cells(item, metadata)
    reasons = review.get("reasons") or _sorting_candidate_reasons(item)
    categories = review.get("categories") or []
    relative_set_path = _report_relative_set_path(item)
    return {
        "priority": str(review.get("priority") or "ready"),
        "review_row_id": _duplicate_review_row_id(
            set_id=set_id,
            relative_set_path=relative_set_path,
            duplicate_context=duplicate_context,
        ),
        "set_id": set_id,
        "source_set_id": set_id,
        "relative_set_path": relative_set_path,
        **_duplicate_cells(duplicate_context),
        "source": _source_cell(item, metadata),
        "type": _type_cell(classification, metadata),
        "first_timestamp": first_timestamp,
        "last_timestamp": last_timestamp,
        "asset_class": str(classification.get("asset_class") or "unknown"),
        "sorting_status": _sorting_candidate_status(item) or "unknown",
        "review_categories": ", ".join(str(value) for value in categories),
        "set_flags": ", ".join(str(value) for value in item.get("set_flags") or []),
        "reasons": "; ".join(str(value) for value in reasons),
        "block_id": str(candidate.get("block_id") or spatial.get("block_id") or ""),
        "suggested_block_id": str(spatial.get("suggested_block_id") or ""),
        "route_boundary_id": str(spatial.get("route_boundary_id") or ""),
        "suggested_route_boundary_id": str(spatial.get("suggested_route_boundary_id") or ""),
        "best_fit_block_id": str(best_fit.get("block_id") or ""),
        "best_fit_route_boundary_id": str(best_fit.get("route_boundary_id") or ""),
        "best_fit_boundary_type": str(best_fit.get("boundary_type") or ""),
        "best_fit_confidence": str(best_fit.get("confidence") or ""),
        "best_fit_identity_confidence": str(best_fit.get("identity_confidence") or ""),
        "best_fit_identity": _percent_cell(best_fit.get("identity_percent")),
        "best_fit_coverage_completeness": str(best_fit.get("coverage_completeness") or ""),
        "best_fit_coverage": _best_fit_coverage_cell(best_fit),
        "assignment_confidence": str(spatial.get("assignment_confidence") or ""),
        "block_counts": _compact_json_cell(spatial.get("block_counts") or {}),
        "route_boundary_counts": _compact_json_cell(
            spatial.get("route_boundary_counts") or {}
        ),
        "contained_field_blocks": _compact_json_cell(
            boundary_fit.get("contained_field_blocks") or []
        ),
        "contained_route_boundaries": _compact_json_cell(
            boundary_fit.get("contained_route_boundaries") or []
        ),
        "combination_candidate_blocks": _compact_json_cell(
            sorted(
                {
                    str(candidate.get("block_id") or "")
                    for candidate in combination_candidates
                    if str(candidate.get("block_id") or "")
                }
            )
        ),
        "combination_candidate_sets": _compact_json_cell(
            [
                candidate.get("member_relative_set_paths") or []
                for candidate in combination_candidates
            ]
        ),
        "mixed_split_blocks": _compact_json_cell(
            sorted(
                {
                    str(block)
                    for candidate in mixed_candidates
                    for block in candidate.get("split_block_ids") or []
                    if str(block).strip()
                }
            )
        ),
        "route_continuation_boundary": _compact_json_cell(
            sorted(
                {
                    str(candidate.get("route_boundary_id") or "")
                    for candidate in route_continuations
                    if str(candidate.get("route_boundary_id") or "")
                }
            )
        ),
        "route_continuation_sets": _compact_json_cell(
            [
                candidate.get("member_relative_set_paths") or []
                for candidate in route_continuations
            ]
        ),
        **_build_review_gps_cells(sidecar, embedded),
        "average_altitude_m": _average_altitude_cell(altitude),
        "capture_geometry": str(capture_geometry.get("geometry_source") or ""),
        "destination_uri": str(candidate.get("destination_uri") or ""),
        **_empty_split_cells(),
    }


def _duplicate_cells(duplicate_context: _Mapping[str, _Any] | None) -> dict[str, _Any]:
    """Return operator-facing duplicate-set evidence cells."""

    if not duplicate_context:
        return {
            "duplicate_set_count": "",
            "duplicate_set_index": "",
            "duplicate_set_same_block": "",
            "duplicate_set_block_id": "",
            "duplicate_classification": "",
            "duplicate_set_paths": "",
        }
    return {
        "duplicate_set_count": duplicate_context.get("duplicate_set_count") or "",
        "duplicate_set_index": duplicate_context.get("duplicate_set_index") or "",
        "duplicate_set_same_block": (
            "yes" if duplicate_context.get("duplicate_set_same_block") else "no"
        ),
        "duplicate_set_block_id": str(duplicate_context.get("duplicate_set_block_id") or ""),
        "duplicate_classification": str(
            duplicate_context.get("duplicate_classification") or ""
        ),
        "duplicate_set_paths": _compact_json_cell(
            duplicate_context.get("duplicate_set_paths") or []
        ),
    }


def _source_cell(item: _Mapping[str, _Any], metadata: _Mapping[str, _Any]) -> str:
    """Return the normalized source label for a set."""

    source = str(metadata.get("source") or "").strip()
    if source:
        return source
    relative_path = _report_relative_set_path(item).strip("/")
    return relative_path.split("/", 1)[0].lower() if relative_path else ""


def _best_fit_coverage_cell(best_fit: _Mapping[str, _Any]) -> str:
    """Return a percentage-formatted best-fit coverage value when it is present."""

    return _percent_cell(best_fit.get("coverage_percent"))


def _percent_cell(value: object) -> str:
    """Return a percentage-formatted scalar when one is present."""

    if value is None or value == "":
        return ""
    try:
        return f"{float(_cast(str | int | float, value)):.1f}%"
    except (TypeError, ValueError):
        return str(value)


def _type_cell(
    classification: _Mapping[str, _Any],
    metadata: _Mapping[str, _Any],
) -> str:
    """Return the operator-facing media type label for a set."""

    asset_class = str(classification.get("asset_class") or "")
    media_kind_counts = dict(metadata.get("media_kind_counts") or {})
    has_video = int(media_kind_counts.get("video") or 0) > 0
    has_image = any(int(media_kind_counts.get(kind) or 0) > 0 for kind in ("image", "raster"))
    if asset_class == "i360_row_video":
        return "360"
    if asset_class == "drone_multispectral":
        return "multispectral imgs"
    if has_video and has_image:
        return "mixed"
    if asset_class == "drone_rgb_video" or has_video:
        return "video"
    if asset_class == "drone_rgb_image" or has_image:
        return "rgb imgs"
    return "mixed"


def _set_timestamp_cells(
    item: _Mapping[str, _Any],
    metadata: _Mapping[str, _Any],
) -> tuple[str, str]:
    """Return first and last capture timestamps for primary media in a set.

    Args:
        item: Intake-set record containing its file records.
        metadata: Extracted set metadata containing the capture-date fallback.

    Returns:
        The earliest and latest filename timestamps, or the set capture date twice when no
        primary filename exposes a valid date.
    """

    timestamps = sorted(
        timestamp
        for file_record in item.get("files") or []
        if isinstance(file_record, _Mapping) and _is_primary_media_file(file_record)
        for timestamp in [_filename_metadata_timestamp(file_record.get("filename_metadata"))]
        if timestamp
    )
    if timestamps:
        return timestamps[0], timestamps[-1]
    capture_date = str(metadata.get("capture_date") or "")
    return capture_date, capture_date


def _is_primary_media_file(file_record: _Mapping[str, _Any]) -> bool:
    """Return whether a file should contribute capture timestamps."""

    if str(file_record.get("role") or "") == "sidecar":
        return False
    return str(file_record.get("media_kind") or "") in {"image", "raster", "video"}


def _average_altitude_cell(altitude: _Mapping[str, _Any]) -> str:
    """Return a compact average altitude cell in meters."""

    value = altitude.get("average_altitude_m")
    try:
        return f"{float(_cast(str | int | float, value)):.2f}"
    except (TypeError, ValueError):
        return ""


__all__ = ["build_base_review_row"]
