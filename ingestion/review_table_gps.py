"""Build GPS evidence cells for operator review-table rows.

Review-table artifacts flatten sidecar and embedded GPS summaries into CSV-friendly
columns.  This module owns the source labels, point normalization, first/last coordinate
selection, and compact sample serialization used by ``review_table`` row assembly.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from ingestion.review_table_cells import compact_json_cell


def build_review_gps_cells(
    sidecar: Mapping[str, Any],
    embedded: Mapping[str, Any],
    inferred: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return GPS-related review-table cells from parsed metadata summaries.

    Sidecar and embedded summaries are expected to follow the shape emitted by the
    unsorted-intake metadata extraction pipeline: ``point_count`` values are numeric, optional
    ``points`` entries are ``[lon, lat]`` pairs, and ``first_point`` / ``last_point`` provide
    fallback coordinates when the full sample list is absent.

    Args:
        sidecar: GPS summary parsed from sidecar files such as CSV, GPX, or SRT sidecars.
        embedded: GPS summary parsed from embedded media metadata.

    Returns:
        Review-table cells for ``gps_point_count``, ``gps_source``, first/last longitude and
        latitude fields, and compact JSON ``gps_sample_points``.

    Raises:
        TypeError: If a present ``point_count`` value cannot be passed to ``int``.
        ValueError: If a present ``point_count`` value cannot be coerced to an integer.

    Examples:
        >>> cells = build_review_gps_cells(
        ...     {"point_count": 1, "points": [[-122.4, 38.5]]},
        ...     {"point_count": 0},
        ... )
        >>> cells["gps_source"]
        'sidecar'
        >>> cells["first_gps_lon"]
        '-122.40000000'
    """

    if inferred and int(inferred.get("point_count") or 0) > 0:
        cells = build_review_gps_cells(sidecar, embedded)
        inferred_cells = build_review_gps_cells({}, inferred)
        inferred_cells["gps_point_count"] += cells["gps_point_count"]
        inferred_cells["gps_source"] = ",".join(
            source for source in (cells["gps_source"], "i360_timestamp_match") if source
        )
        if cells["gps_point_count"]:
            inferred_cells["first_gps_lon"] = cells["first_gps_lon"]
            inferred_cells["first_gps_lat"] = cells["first_gps_lat"]
        inferred_cells["gps_sample_points"] = compact_json_cell(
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
        "gps_sample_points": compact_json_cell(gps_points),
    }


def _gps_source(
    sidecar: Mapping[str, Any],
    embedded: Mapping[str, Any],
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
    sidecar: Mapping[str, Any],
    embedded: Mapping[str, Any],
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
    sidecar: Mapping[str, Any],
    embedded: Mapping[str, Any],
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
    sidecar: Mapping[str, Any],
    embedded: Mapping[str, Any],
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


def _normalized_point(value: Any) -> list[float] | None:
    """Normalize a serialized GPS point to ``[lon, lat]``.

    Args:
        value: Candidate coordinate pair.

    Returns:
        A two-item ``[lon, lat]`` list with float values, or ``None`` when the candidate is not
        a non-string two-item sequence with numeric coordinates.
    """

    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) != 2:
        return None
    try:
        lon = float(value[0])
        lat = float(value[1])
    except (TypeError, ValueError):
        return None
    return [lon, lat]


def _point_value(point: Sequence[float] | None, index: int) -> str:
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
