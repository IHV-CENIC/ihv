"""Best-fit helpers for overlapping field and route boundary matches."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.spatial_route_boundaries import (
    FIELD_BLOCK_KIND,
    ROUTE_BOUNDARY_KIND,
    is_route_boundary,
)
from scripts.ihv_sorter.kml_blocks import ordered_block_count_payload, ranked_block_counts

DOMINANT_FIELD_BLOCK_RATIO = 0.75
DOMINANT_ROUTE_BOUNDARY_RATIO = 0.75
HIGH_FIT_RATIO = 0.95


def preferred_point_boundary(hits: Sequence[str]) -> str | None:
    """Return the point hit to use for ordered section analysis.

    Route boundaries intentionally overlap field blocks. For split-candidate
    sectioning, field blocks carry the useful contiguity signal; route
    boundaries remain a fallback when no field block contains the point.
    """

    field_hits = sorted(block_id for block_id in hits if not is_route_boundary(block_id))
    if field_hits:
        return field_hits[0]
    route_hits = sorted(block_id for block_id in hits if is_route_boundary(block_id))
    if route_hits:
        return route_hits[0]
    return sorted(hits)[0] if hits else None


def build_best_fit_analysis(
    block_counts: Mapping[str, int],
    point_count: int,
) -> dict[str, Any] | None:
    """Return report evidence for the best matching field or route boundary.

    The analysis deliberately prefers a dominant field block over an overlapping
    route boundary. A route boundary wins only when it is dominant and no field
    block reaches the field-block dominance threshold.
    """

    if point_count <= 0:
        return None
    positive_counts = {
        str(block_id): int(count)
        for block_id, count in block_counts.items()
        if str(block_id).strip() and _positive_int(count) > 0
    }
    if not positive_counts:
        return None

    field_counts = {
        block_id: count
        for block_id, count in positive_counts.items()
        if not is_route_boundary(block_id)
    }
    route_counts = {
        block_id: count
        for block_id, count in positive_counts.items()
        if is_route_boundary(block_id)
    }
    if not route_counts and len(field_counts) <= 1:
        return None
    top_field = _top_count(field_counts)
    top_route = _top_count(route_counts)
    selected = _select_best_fit(top_field, top_route, point_count)
    if selected is None:
        return None

    selected_id, selected_kind, method = selected
    selected_count = positive_counts[selected_id]
    coverage_ratio = selected_count / point_count
    payload: dict[str, Any] = {
        "block_id": selected_id,
        "boundary_kind": selected_kind,
        "confidence": _fit_confidence(coverage_ratio, method),
        "coverage_percent": _percent(selected_count, point_count),
        "coverage_ratio": round(coverage_ratio, 4),
        "method": method,
        "point_count": point_count,
        "reasons": _fit_reasons(method, selected_id),
    }
    if field_counts:
        payload["field_block_counts"] = ordered_block_count_payload(field_counts)
    if route_counts:
        payload["route_boundary_counts"] = ordered_block_count_payload(route_counts)
    if top_field is not None:
        payload["top_field_block_id"] = top_field[0]
        payload["top_field_block_percent"] = _percent(top_field[1], point_count)
    if top_route is not None:
        payload["top_route_boundary_id"] = top_route[0]
        payload["top_route_boundary_percent"] = _percent(top_route[1], point_count)
    return payload


def best_fit_suggestion(
    best_fit: Mapping[str, object] | None,
    fallback_block_id: str,
) -> str:
    """Return the operator suggestion implied by a best-fit payload.

    Args:
        best_fit: Best-fit analysis payload from ``build_best_fit_analysis``.
        fallback_block_id: Block ID to use when the best-fit payload is absent,
            weak, or does not name a usable block.

    Returns:
        The high- or medium-confidence best-fit block ID when available;
        otherwise ``fallback_block_id``.
    """

    if isinstance(best_fit, Mapping) and best_fit.get("confidence") in {"high", "medium"}:
        block_id = str(best_fit.get("block_id") or "").strip()
        if block_id:
            return block_id
    return fallback_block_id


def is_weak_route_boundary_best_fit(
    best_fit: object,
    block_id: str,
) -> bool:
    """Return whether a best-fit payload is a low-confidence route-boundary match.

    Args:
        best_fit: Candidate best-fit payload, if one was computed.
        block_id: Current assignment block being evaluated.

    Returns:
        ``True`` when ``best_fit`` names ``block_id`` as a route boundary with
        low confidence.
    """

    if not isinstance(best_fit, Mapping):
        return False
    if best_fit.get("boundary_kind") != ROUTE_BOUNDARY_KIND:
        return False
    if str(best_fit.get("block_id") or "") != block_id:
        return False
    return best_fit.get("confidence") == "low"


def _select_best_fit(
    top_field: tuple[str, int] | None,
    top_route: tuple[str, int] | None,
    point_count: int,
) -> tuple[str, str, str] | None:
    if top_field is not None:
        field_ratio = top_field[1] / point_count
        if field_ratio >= DOMINANT_FIELD_BLOCK_RATIO:
            return (top_field[0], FIELD_BLOCK_KIND, "dominant_field_block")
    if top_route is not None:
        route_ratio = top_route[1] / point_count
        if route_ratio >= DOMINANT_ROUTE_BOUNDARY_RATIO:
            return (top_route[0], ROUTE_BOUNDARY_KIND, "dominant_route_boundary")
    if top_field is not None:
        return (top_field[0], FIELD_BLOCK_KIND, "weak_field_block")
    if top_route is not None:
        return (top_route[0], ROUTE_BOUNDARY_KIND, "weak_route_boundary")
    return None


def _top_count(block_counts: Mapping[str, int]) -> tuple[str, int] | None:
    ranked = ranked_block_counts(block_counts)
    return ranked[0] if ranked else None


def _fit_confidence(coverage_ratio: float, method: str) -> str:
    if method.startswith("weak_"):
        return "low"
    return "high" if coverage_ratio >= HIGH_FIT_RATIO else "medium"


def _fit_reasons(method: str, block_id: str) -> list[str]:
    if method == "dominant_field_block":
        return [f"dominant field-block fit: {block_id}"]
    if method == "dominant_route_boundary":
        return [f"dominant UgCS route-boundary fit: {block_id}"]
    if method == "weak_field_block":
        return [f"weak field-block fit; operator review required: {block_id}"]
    if method == "weak_route_boundary":
        return [f"weak route-boundary fit; operator review required: {block_id}"]
    return []


def _positive_int(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return parsed if parsed > 0 else 0


def _percent(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(count / total * 100, 1)


__all__ = [
    "DOMINANT_FIELD_BLOCK_RATIO",
    "DOMINANT_ROUTE_BOUNDARY_RATIO",
    "best_fit_suggestion",
    "build_best_fit_analysis",
    "is_weak_route_boundary_best_fit",
    "preferred_point_boundary",
]
