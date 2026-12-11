"""Project complete intake-set evidence into base operator review rows.

Own normal-row cells, private GPS selection and inferred samples, timestamps,
classification and duplicate display. Shared metadata, identity, JSON cells and
split-cell schema retain independent contracts."""

from __future__ import annotations
from typing import Any as _Any, Mapping as _Mapping, cast as _cast, Sequence as _Sequence
from common.values.text_values import (
    sorted_unique_nonempty_strings as _sorted_unique_nonempty_strings,
)
from ingestion.contracts.filename_metadata import (
    filename_metadata_timestamp as _filename_metadata_timestamp,
)
from ingestion.contracts.metadata_file_contracts import (
    is_primary_media_file as _is_primary_media_file,
)
from ingestion.media.report_set_duplicates import (
    duplicate_review_row_id as _duplicate_review_row_id,
)
from ingestion.contracts.report_sets import (
    report_relative_set_path as _report_relative_set_path,
    report_set_id as _report_set_id,
)
from ingestion.review.review_table_cells import compact_json_cell as _compact_json_cell
from ingestion.review.review_table_split_cells import empty_split_cells as _empty_split_cells
from ingestion.contracts.sorting_candidates import (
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
        "best_fit_coverage": _percent_cell(best_fit.get("coverage_percent")),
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
            _sorted_unique_nonempty_strings(
                str(candidate.get("block_id") or "") for candidate in combination_candidates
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
            _sorted_unique_nonempty_strings(
                str(candidate.get("route_boundary_id") or "")
                for candidate in route_continuations
            )
        ),
        "route_continuation_sets": _compact_json_cell(
            [
                candidate.get("member_relative_set_paths") or []
                for candidate in route_continuations
            ]
        ),
        **_build_review_gps_cells(sidecar, embedded, metadata.get("inferred_gps_summary")),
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

    timestamps = [
        timestamp
        for file_record in item.get("files") or []
        if isinstance(file_record, _Mapping) and _is_primary_media_file(file_record)
        for timestamp in [_filename_metadata_timestamp(file_record.get("filename_metadata"))]
        if timestamp
    ]
    if timestamps:
        return min(timestamps), max(timestamps)
    capture_date = str(metadata.get("capture_date") or "")
    return capture_date, capture_date


def _average_altitude_cell(altitude: _Mapping[str, _Any]) -> str:
    """Return a compact average altitude cell in meters."""

    value = altitude.get("average_altitude_m")
    try:
        return f"{float(_cast(str | int | float, value)):.2f}"
    except (TypeError, ValueError):
        return ""


def _build_review_gps_cells(
    sidecar: _Mapping[str, _Any],
    embedded: _Mapping[str, _Any],
    inferred: _Mapping[str, _Any] | None = None,
) -> dict[str, _Any]:
    """Return GPS-related review-table cells from parsed metadata summaries.

    Sidecar and embedded summaries are expected to follow the shape emitted by the
    unsorted-intake metadata extraction pipeline: ``point_count`` values are numeric, optional
    ``points`` entries are ``[lon, lat]`` pairs, and ``first_point`` / ``last_point`` provide
    fallback coordinates when the full sample list is absent.

    Args:
        sidecar: GPS summary parsed from sidecar files such as CSV, GPX, or SRT sidecars.
        embedded: GPS summary parsed from embedded media metadata.
        inferred: Optional timestamp-matched GPS summary appended after direct
            evidence. Its last point is retained; direct first coordinates win
            when the direct summaries report a nonzero combined point count.

    Returns:
        Review-table cells for ``gps_point_count``, ``gps_source``, first/last longitude and
        latitude fields, and compact JSON ``gps_sample_points``.

    Raises:
        TypeError: If a present ``point_count`` value cannot be passed to ``int``.
        ValueError: If a present ``point_count`` value cannot be coerced to an integer.

    Examples:
        >>> cells = _build_review_gps_cells(
        ...     {"point_count": 1, "points": [[-122.4, 38.5]]},
        ...     {"point_count": 0},
        ... )
        >>> cells["gps_source"]
        'sidecar'
        >>> cells["first_gps_lon"]
        '-122.40000000'
    """

    if inferred and int(inferred.get("point_count") or 0) > 0:
        cells = _build_review_gps_cells(sidecar, embedded)
        inferred_cells = _build_review_gps_cells({}, inferred)
        inferred_cells["gps_point_count"] += cells["gps_point_count"]
        inferred_cells["gps_source"] = ",".join(
            source for source in (cells["gps_source"], "i360_timestamp_match") if source
        )
        if cells["gps_point_count"]:
            inferred_cells["first_gps_lon"] = cells["first_gps_lon"]
            inferred_cells["first_gps_lat"] = cells["first_gps_lat"]
        inferred_cells["gps_sample_points"] = _compact_json_cell(
            _gps_sample_points(sidecar, embedded) + _gps_sample_points({}, inferred)
        )
        return inferred_cells
    gps_points = _gps_sample_points(sidecar, embedded)
    first_point = gps_points[0] if gps_points else _first_summary_point(sidecar, embedded)
    last_point = gps_points[-1] if gps_points else _last_summary_point(sidecar, embedded)
    return {
        "gps_point_count": int(sidecar.get("point_count", 0))
        + int(embedded.get("point_count", 0)),
        "gps_source": _gps_source(sidecar, embedded),
        "first_gps_lon": _point_value(first_point, 0),
        "first_gps_lat": _point_value(first_point, 1),
        "last_gps_lon": _point_value(last_point, 0),
        "last_gps_lat": _point_value(last_point, 1),
        "gps_sample_points": _compact_json_cell(gps_points),
    }


def _gps_source(
    sidecar: _Mapping[str, _Any],
    embedded: _Mapping[str, _Any],
) -> str:
    """Return the source classes that contributed GPS evidence.

    Args:
        sidecar: Sidecar GPS summary.
        embedded: Embedded metadata GPS summary.

    Returns:
        A comma-separated source label containing ``sidecar``, ``embedded``, both labels in
        that order, or an empty string when neither summary reports points.
    """

    sources = []
    if int(sidecar.get("point_count") or 0) > 0:
        sources.append("sidecar")
    if int(embedded.get("point_count") or 0) > 0:
        sources.append("embedded")
    return ",".join(sources)


def _gps_sample_points(
    sidecar: _Mapping[str, _Any],
    embedded: _Mapping[str, _Any],
) -> list[list[float]]:
    """Return serialized GPS point samples from sidecar and embedded summaries.

    Args:
        sidecar: Sidecar GPS summary that may contain a ``points`` sequence.
        embedded: Embedded metadata GPS summary that may contain a ``points`` sequence.

    Returns:
        Valid ``[lon, lat]`` samples in sidecar-then-embedded order.  Malformed point values
        are skipped so a single bad sample does not remove other review evidence.
    """

    points: list[list[float]] = []
    for metadata in (sidecar, embedded):
        for point in metadata.get("points") or []:
            normalized = _normalized_point(point)
            if normalized is not None:
                points.append(normalized)
    return points


def _first_summary_point(
    sidecar: _Mapping[str, _Any],
    embedded: _Mapping[str, _Any],
) -> list[float] | None:
    """Return the first GPS summary point when full samples are absent.

    Args:
        sidecar: Sidecar GPS summary that may include ``first_point``.
        embedded: Embedded metadata GPS summary that may include ``first_point``.

    Returns:
        The first normalized fallback coordinate, preferring sidecar evidence over embedded
        evidence, or ``None`` when no valid fallback exists.
    """

    for metadata in (sidecar, embedded):
        point = _normalized_point(metadata.get("first_point"))
        if point is not None:
            return point
    return None


def _last_summary_point(
    sidecar: _Mapping[str, _Any],
    embedded: _Mapping[str, _Any],
) -> list[float] | None:
    """Return the last GPS summary point when full samples are absent.

    Args:
        sidecar: Sidecar GPS summary that may include ``last_point``.
        embedded: Embedded metadata GPS summary that may include ``last_point``.

    Returns:
        The last normalized fallback coordinate, preferring embedded evidence over sidecar
        evidence to match the sidecar-then-embedded sample append order, or ``None`` when no
        valid fallback exists.
    """

    for metadata in (embedded, sidecar):
        point = _normalized_point(metadata.get("last_point"))
        if point is not None:
            return point
    return None


def _normalized_point(value: _Any) -> list[float] | None:
    """Normalize a serialized GPS point to ``[lon, lat]``.

    Args:
        value: Candidate coordinate pair.

    Returns:
        A two-item ``[lon, lat]`` list with float values, or ``None`` when the candidate is not
        a non-string two-item sequence with numeric coordinates.
    """

    if not isinstance(value, _Sequence) or isinstance(value, str) or len(value) != 2:
        return None
    try:
        lon = float(value[0])
        lat = float(value[1])
    except (TypeError, ValueError):
        return None
    return [lon, lat]


def _point_value(point: _Sequence[float] | None, index: int) -> str:
    """Return one coordinate value for CSV output.

    Args:
        point: Normalized ``[lon, lat]`` coordinate pair, or ``None`` when no point is
            available.
        index: Coordinate index to render.

    Returns:
        A fixed-eight-decimal coordinate string, or an empty string when ``point`` is ``None``.

    Raises:
        IndexError: If ``index`` does not refer to an item in ``point``.
        TypeError: If the selected coordinate cannot be converted to ``float``.
        ValueError: If the selected coordinate cannot be converted to ``float``.
    """

    if point is None:
        return ""
    return f"{float(point[index]):.8f}"


__all__ = ["build_base_review_row"]
