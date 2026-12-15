"""Best-fit helpers for explicitly separated field and UgCS point matches."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ingestion.spatial.spatial_kml import (
    UGCS_ROUTE_BOUNDARY_TYPE,
    VINEYARD_BLOCK_BOUNDARY_TYPE,
)
from common.values.numeric_values import (
    percentage_or_zero as _percent,
    positive_int_or_zero as _positive_int,
)
from ingestion.spatial.blocks.hit_summaries import (
    ordered_block_count_payload,
    ranked_block_counts,
)

DOMINANT_FIELD_BLOCK_RATIO = 0.75
DOMINANT_ROUTE_BOUNDARY_RATIO = 0.75
HIGH_FIT_RATIO = 0.95


def preferred_point_boundary(
    field_hits: Sequence[str],
    route_boundary_hits: Sequence[str],
) -> tuple[str, str] | None:
    """Return the preferred typed point hit, always favoring a physical field."""

    fields = sorted(field_hits)
    if fields:
        return (VINEYARD_BLOCK_BOUNDARY_TYPE, fields[0])
    routes = sorted(route_boundary_hits)
    if routes:
        return (UGCS_ROUTE_BOUNDARY_TYPE, routes[0])
    return None


def build_best_fit_analysis(
    block_counts: Mapping[str, int],
    route_boundary_counts: Mapping[str, int],
    point_count: int,
) -> dict[str, Any] | None:
    """Return best-fit evidence without merging route IDs into block counts."""

    if point_count <= 0:
        return None
    field_counts = _positive_counts(block_counts)
    route_counts = _positive_counts(route_boundary_counts)
    if not field_counts and not route_counts:
        return None
    if not route_counts and len(field_counts) <= 1:
        return None

    top_field = _top_count(field_counts)
    top_route = _top_count(route_counts)
    selected = _select_best_fit(top_field, top_route, point_count)
    if selected is None:
        return None

    selected_id, selected_type, method = selected
    selected_counts = (
        route_counts if selected_type == UGCS_ROUTE_BOUNDARY_TYPE else field_counts
    )
    selected_count = selected_counts[selected_id]
    coverage_ratio = selected_count / point_count
    identity = (
        {"route_boundary_id": selected_id}
        if selected_type == UGCS_ROUTE_BOUNDARY_TYPE
        else {"block_id": selected_id}
    )
    payload: dict[str, Any] = {
        **identity,
        "boundary_type": selected_type,
        "confidence": _fit_confidence(coverage_ratio, method),
        "identity_confidence": _fit_confidence(coverage_ratio, method),
        "identity_percent": _percent(selected_count, point_count),
        "identity_ratio": round(coverage_ratio, 4),
        "coverage_completeness": "not_assessed",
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


def best_fit_block_suggestion(
    best_fit: Mapping[str, object] | None,
    fallback_block_id: str,
) -> str:
    """Return a confident physical-block suggestion or the supplied fallback."""

    if isinstance(best_fit, Mapping) and best_fit.get("confidence") in {"high", "medium"}:
        block_id = str(best_fit.get("block_id") or "").strip()
        if block_id:
            return block_id
    return fallback_block_id


def is_weak_route_boundary_best_fit(
    best_fit: object,
    route_boundary_id: str,
) -> bool:
    """Return whether best-fit evidence names one low-confidence UgCS route."""

    if not isinstance(best_fit, Mapping):
        return False
    if best_fit.get("boundary_type") != UGCS_ROUTE_BOUNDARY_TYPE:
        return False
    if str(best_fit.get("route_boundary_id") or "") != route_boundary_id:
        return False
    return best_fit.get("confidence") == "low"


def _positive_counts(counts: Mapping[str, int]) -> dict[str, int]:
    """Normalize positive counts in one already typed category."""

    return {
        str(boundary_id): int(count)
        for boundary_id, count in counts.items()
        if str(boundary_id).strip() and _positive_int(count) > 0
    }


def _select_best_fit(
    top_field: tuple[str, int] | None,
    top_route: tuple[str, int] | None,
    point_count: int,
) -> tuple[str, str, str] | None:
    """Choose the boundary a capture set belongs to, and how confident that is.

    A field block wins over a route boundary at the same coverage, because a block is
    the unit the vineyard is managed by. A fit below the dominant ratio is still
    reported, but marked weak so an operator reviews it.

    Args:
        top_field: Best field-block match and its point count, or None.
        top_route: Best route-boundary match and its point count, or None.
        point_count: Points considered for the fit.

    Returns:
        The boundary ID, its type, and the method name, or None when nothing matched.
    """

    if top_field is not None and top_field[1] / point_count >= DOMINANT_FIELD_BLOCK_RATIO:
        return (top_field[0], VINEYARD_BLOCK_BOUNDARY_TYPE, "dominant_field_block")
    if top_route is not None and top_route[1] / point_count >= DOMINANT_ROUTE_BOUNDARY_RATIO:
        return (top_route[0], UGCS_ROUTE_BOUNDARY_TYPE, "dominant_route_boundary")
    if top_field is not None:
        return (top_field[0], VINEYARD_BLOCK_BOUNDARY_TYPE, "weak_field_block")
    if top_route is not None:
        return (top_route[0], UGCS_ROUTE_BOUNDARY_TYPE, "weak_route_boundary")
    return None


def _top_count(counts: Mapping[str, int]) -> tuple[str, int] | None:
    """Return the highest-ranked boundary and its count, or None when there is none."""

    ranked = ranked_block_counts(counts)
    return ranked[0] if ranked else None


def _fit_confidence(coverage_ratio: float, method: str) -> str:
    """Grade one fit as low, medium, or high confidence.

    A weak method is always low, whatever its coverage, because the method itself is
    what the operator must review.
    """

    if method.startswith("weak_"):
        return "low"
    return "high" if coverage_ratio >= HIGH_FIT_RATIO else "medium"


def _fit_reasons(method: str, boundary_id: str) -> list[str]:
    """Explain one fit method in reviewer-facing terms, naming the boundary."""

    if method == "dominant_field_block":
        return [f"dominant field-block fit: {boundary_id}"]
    if method == "dominant_route_boundary":
        return [f"dominant UgCS route-boundary fit: {boundary_id}"]
    if method == "weak_field_block":
        return [f"weak field-block fit; operator review required: {boundary_id}"]
    if method == "weak_route_boundary":
        return [f"weak route-boundary fit; operator review required: {boundary_id}"]
    return []


__all__ = [
    "DOMINANT_FIELD_BLOCK_RATIO",
    "DOMINANT_ROUTE_BOUNDARY_RATIO",
    "best_fit_block_suggestion",
    "build_best_fit_analysis",
    "is_weak_route_boundary_best_fit",
    "preferred_point_boundary",
]
