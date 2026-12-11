"""Detect time-adjacent fragments from the same drone route mission."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
import re
from itertools import combinations, pairwise
from typing import Any
from zoneinfo import ZoneInfo

from ingestion.contracts.filename_metadata import filename_metadata_timestamp
from ingestion.contracts.metadata_file_contracts import is_primary_media_file
from ingestion.contracts.report_sets import report_capture_source, report_set_reference
from ingestion.contracts.set_relation_candidates import append_unique_set_candidate
from ingestion.contracts.sorting_candidates import require_sorting_review
from ingestion.spatial.spatial_capture_boundary_policy import UAV_SOURCE_TOKENS
from common.io.json_helpers import mapping_or_empty as _mapping
from common.values.numeric_values import finite_float

ROUTE_CONTINUATION_MAX_GAP_SECONDS = 30 * 60
ROUTE_CONTINUATION_MIN_POINT_RATIO = 0.75
ROUTE_CONTINUATION_HIGH_POINT_RATIO = 0.95
ROUTE_CONTINUATION_MAX_MEAN_ALTITUDE_DIFFERENCE_M = 15.0
_PATH_TIMESTAMP_RE = re.compile(r"(?P<date>20\d{6})[_-]?(?P<time>\d{6})")
_PACIFIC_TIME_ZONE = ZoneInfo("America/Los_Angeles")


def annotate_route_continuations(records: Sequence[dict[str, Any]]) -> None:
    """Annotate consecutive records that plausibly continue one route flight.

    Records are expected in capture order and already scoped to one source and capture day.
    A candidate requires the same dominant route, no more than a 30-minute gap, and compatible
    altitude summaries. Missing altitude evidence lowers confidence; incompatible altitude
    reference or mean values prevents a match.

    Args:
        records: Mutable set records ordered by capture time.
    """

    chain: list[tuple[dict[str, Any], _RouteEvidence]] = []
    for record in records:
        evidence = _route_evidence(record)
        if evidence is None:
            _flush_chain(chain)
            chain = []
            continue
        if chain and not _continues(chain, record, evidence):
            _flush_chain(chain)
            chain = []
        chain.append((record, evidence))
    _flush_chain(chain)


class _RouteEvidence:
    """Compact dominant-route evidence retained while building a chain."""

    def __init__(
        self,
        route_boundary_id: str,
        point_count: int,
        route_point_count: int,
        boundary_match: Mapping[str, Any] | None,
    ) -> None:
        """Retain one route continuation candidate.

        Args:
            route_boundary_id: Route boundary this candidate continues.
            point_count: Points in the capture set.
            route_point_count: Points that fall inside the route boundary.
            boundary_match: Boundary match evidence, when one was found.
        """

        self.route_boundary_id = route_boundary_id
        self.point_count = point_count
        self.route_point_count = route_point_count
        self.point_ratio = route_point_count / point_count
        self.boundary_match = boundary_match


def _route_evidence(record: Mapping[str, Any]) -> _RouteEvidence | None:
    """Return dominant route evidence for one set, if present."""

    source = report_capture_source(record)
    asset_class = str(
        _mapping(record.get("classification")).get("asset_class")
        or record.get("asset_class")
        or ""
    )
    if source not in UAV_SOURCE_TOKENS or not asset_class.startswith("drone_"):
        return None
    spatial = _mapping(_mapping(record.get("extracted_metadata")).get("spatial_assignment"))
    point_count = int(spatial.get("point_count") or 0)
    route_counts = _mapping(spatial.get("route_boundary_counts"))
    ranked = sorted(
        (
            (str(route_id), int(count or 0))
            for route_id, count in route_counts.items()
            if str(route_id).strip() and int(count or 0) > 0
        ),
        key=lambda item: (-item[1], item[0]),
    )
    if point_count <= 0 or not ranked:
        return None
    route_id, route_count = ranked[0]
    if route_count / point_count < ROUTE_CONTINUATION_MIN_POINT_RATIO:
        return None
    return _RouteEvidence(
        route_id,
        point_count,
        route_count,
        _route_boundary_match(spatial, route_id),
    )


def _continues(
    chain: Sequence[tuple[dict[str, Any], _RouteEvidence]],
    record: Mapping[str, Any],
    evidence: _RouteEvidence,
) -> bool:
    """Return whether a record safely extends the current route chain."""

    previous_record, previous_evidence = chain[-1]
    if evidence.route_boundary_id != previous_evidence.route_boundary_id:
        return False
    previous_day = pacific_capture_day(previous_record)
    current_day = pacific_capture_day(record)
    if previous_day is None or current_day is None or previous_day != current_day:
        return False
    gap_seconds = _capture_gap_seconds(previous_record, record)
    if gap_seconds is None or not 0 <= gap_seconds <= ROUTE_CONTINUATION_MAX_GAP_SECONDS:
        return False
    return all(_altitude_compatibility(member, record)[0] for member, _ in chain)


def _flush_chain(chain: Sequence[tuple[dict[str, Any], _RouteEvidence]]) -> None:
    """Attach one completed route chain to all participating records."""

    if len(chain) < 2:
        return
    records = [item[0] for item in chain]
    evidence = [item[1] for item in chain]
    altitude_checks = [
        _altitude_compatibility(first, second) for first, second in combinations(records, 2)
    ]
    gaps = [
        gap
        for first, second in pairwise(records)
        if (gap := _capture_gap_seconds(first, second)) is not None
    ]
    candidate = {
        "action": "combine_time_adjacent_route_sets",
        "candidate": True,
        "confidence": (
            "high"
            if all(
                item.point_ratio >= ROUTE_CONTINUATION_HIGH_POINT_RATIO for item in evidence
            )
            and all(status == "compatible" for _, status, _, _ in altitude_checks)
            else "medium"
        ),
        "boundary_type": "ugcs_route_boundary",
        "route_boundary_id": evidence[0].route_boundary_id,
        "member_set_ids": [report_set_reference(record) for record in records],
        "member_relative_set_paths": [
            str(record.get("relative_set_path") or "") for record in records
        ],
        "max_gap_seconds": max(gaps, default=0.0),
        "summed_route_identity_percent": round(
            sum(item.point_ratio for item in evidence) * 100,
            2,
        ),
        "altitude_compatibility": _chain_altitude_status(altitude_checks),
        "max_mean_altitude_difference_m": max(
            (difference for _, _, difference, _ in altitude_checks if difference is not None),
            default=None,
        ),
        "altitude_references": sorted(
            {reference for _, _, _, reference in altitude_checks if reference}
        ),
        "contributions": [
            _contribution(record, item) for record, item in zip(records, evidence, strict=True)
        ],
        **_combined_boundary_coverage(evidence),
    }
    reason = (
        f"time-adjacent sets form a {candidate['confidence']} confidence continuation "
        f"of UgCS route {candidate['route_boundary_id']}"
    )
    for record in records:
        append_unique_set_candidate(
            record,
            "route_continuation_candidates",
            candidate,
            identity_fields=("route_boundary_id",),
        )
        require_sorting_review(record, reason)


def _altitude_compatibility(
    first: Mapping[str, Any],
    second: Mapping[str, Any],
) -> tuple[bool, str, float | None, str | None]:
    """Return pair compatibility, status, mean difference, and common reference."""

    first_summary = _mapping(_mapping(first.get("extracted_metadata")).get("altitude_summary"))
    second_summary = _mapping(
        _mapping(second.get("extracted_metadata")).get("altitude_summary")
    )
    first_reference = str(first_summary.get("altitude_reference") or "")
    second_reference = str(second_summary.get("altitude_reference") or "")
    first_mean = finite_float(first_summary.get("average_altitude_m"))
    second_mean = finite_float(second_summary.get("average_altitude_m"))
    if (
        not first_reference
        or not second_reference
        or first_mean is None
        or second_mean is None
    ):
        return True, "unknown", None, None
    if first_reference != second_reference:
        return False, "incompatible", None, None
    difference = round(abs(first_mean - second_mean), 3)
    if difference > ROUTE_CONTINUATION_MAX_MEAN_ALTITUDE_DIFFERENCE_M:
        return False, "incompatible", difference, first_reference
    return True, "compatible", difference, first_reference


def _capture_gap_seconds(first: Mapping[str, Any], second: Mapping[str, Any]) -> float | None:
    """Return the seconds from the first capture end to the second start."""

    first_window = _capture_window(first)
    second_window = _capture_window(second)
    if first_window is None or second_window is None:
        return None
    return round((second_window[0] - first_window[1]).total_seconds(), 3)


def _capture_window(record: Mapping[str, Any]) -> tuple[datetime, datetime] | None:
    """Return primary filename timestamp bounds for one set."""

    timestamps = sorted(
        parsed
        for file_record in record.get("files") or []
        if isinstance(file_record, Mapping) and is_primary_media_file(file_record)
        for timestamp in [filename_metadata_timestamp(file_record.get("filename_metadata"))]
        if "T" in timestamp
        for parsed in [_parse_timestamp(timestamp)]
        if parsed is not None
    )
    if not timestamps:
        timestamp = _path_timestamp(str(record.get("relative_set_path") or ""))
        return (timestamp, timestamp) if timestamp is not None else None
    return timestamps[0], timestamps[-1]


def pacific_capture_day(record: Mapping[str, Any]) -> str | None:
    """Return one unambiguous Pacific-local capture day for a set."""

    window = _capture_window(record)
    if window is not None:
        start_day = window[0].date()
        end_day = window[1].date()
        return start_day.isoformat() if start_day == end_day else None
    extracted = _mapping(record.get("extracted_metadata"))
    path = _mapping(record.get("path_metadata"))
    sorting = _mapping(record.get("sorting_candidate"))
    capture_date = str(
        extracted.get("capture_date")
        or path.get("capture_date")
        or sorting.get("capture_date")
        or ""
    )
    try:
        return datetime.strptime(capture_date, "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


def _path_timestamp(path: str) -> datetime | None:
    """Return the first compact path timestamp for records without file rows."""

    match = _PATH_TIMESTAMP_RE.search(path)
    if not match:
        return None
    return datetime.strptime(
        match.group("date") + match.group("time"),
        "%Y%m%d%H%M%S",
    ).replace(tzinfo=_PACIFIC_TIME_ZONE)


def _parse_timestamp(value: str) -> datetime | None:
    """Parse a timestamp and normalize it to Pacific local time."""

    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=_PACIFIC_TIME_ZONE)
    return timestamp.astimezone(_PACIFIC_TIME_ZONE)


def _route_boundary_match(
    spatial: Mapping[str, Any],
    route_boundary_id: str,
) -> Mapping[str, Any] | None:
    """Return footprint coverage evidence for one route ID."""

    fit = _mapping(spatial.get("boundary_fit"))
    return next(
        (
            item
            for item in fit.get("ugcs_route_boundaries") or []
            if isinstance(item, Mapping)
            and str(item.get("route_boundary_id") or "") == route_boundary_id
        ),
        None,
    )


def _combined_boundary_coverage(evidence: Sequence[_RouteEvidence]) -> dict[str, Any]:
    """Return union, summed, and overlap route-boundary coverage."""

    matches = [item.boundary_match for item in evidence]
    sample_counts = {
        int(match.get("sample_count") or 0) for match in matches if isinstance(match, Mapping)
    }
    if len(matches) != len(evidence) or len(sample_counts) != 1 or 0 in sample_counts:
        return {}
    sample_count = sample_counts.pop()
    covered = {
        int(index)
        for match in matches
        if isinstance(match, Mapping)
        for index in match.get("covered_sample_indexes") or []
    }
    summed = sum(
        int(match.get("covered_sample_count") or 0)
        for match in matches
        if isinstance(match, Mapping)
    )
    combined_percent = round(len(covered) / sample_count * 100, 2)
    summed_percent = round(summed / sample_count * 100, 2)
    return {
        "combined_coverage_percent": combined_percent,
        "summed_coverage_percent": summed_percent,
        "overlap_coverage_percent": round(max(0.0, summed_percent - combined_percent), 2),
    }


def _contribution(record: Mapping[str, Any], evidence: _RouteEvidence) -> dict[str, Any]:
    """Project one member's timing, identity, coverage, and altitude evidence."""

    window = _capture_window(record)
    altitude = _mapping(_mapping(record.get("extracted_metadata")).get("altitude_summary"))
    match = evidence.boundary_match or {}
    return {
        "set_id": report_set_reference(record),
        "relative_set_path": str(record.get("relative_set_path") or ""),
        "route_point_count": evidence.route_point_count,
        "route_identity_percent": round(evidence.point_ratio * 100, 2),
        "coverage_percent": float(match.get("coverage_percent") or 0.0),
        "average_altitude_m": finite_float(altitude.get("average_altitude_m")),
        "altitude_reference": str(altitude.get("altitude_reference") or "") or None,
        "first_timestamp": window[0].isoformat() if window else None,
        "last_timestamp": window[1].isoformat() if window else None,
    }


def _chain_altitude_status(
    checks: Sequence[tuple[bool, str, float | None, str | None]],
) -> str:
    """Return the weakest altitude-evidence status in a compatible chain."""

    return (
        "unknown" if any(status == "unknown" for _, status, _, _ in checks) else "compatible"
    )


__all__ = [
    "ROUTE_CONTINUATION_HIGH_POINT_RATIO",
    "ROUTE_CONTINUATION_MAX_GAP_SECONDS",
    "ROUTE_CONTINUATION_MAX_MEAN_ALTITUDE_DIFFERENCE_M",
    "ROUTE_CONTINUATION_MIN_POINT_RATIO",
    "annotate_route_continuations",
    "pacific_capture_day",
]
