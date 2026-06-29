"""Tests for spatial route-boundary predicates and review helpers."""

from __future__ import annotations

from map.ingestion.spatial_route_boundaries import (
    route_boundary_assignment_block,
    route_boundary_review_reason,
)


def test_route_boundary_assignment_block_only_returns_route_boundaries() -> None:
    """Field-block assignments should not produce route-boundary review helpers."""

    assert (
        route_boundary_assignment_block({"block_id": "Big 2/Still boundary"})
        == "Big 2/Still boundary"
    )
    assert route_boundary_assignment_block({"block_id": "H5"}) is None
    assert route_boundary_assignment_block(None) is None


def test_route_boundary_review_reason_names_required_field_block_review() -> None:
    """Route-boundary review text should stay centralized for sorting candidates."""

    assert (
        route_boundary_review_reason("Big 2/Still boundary")
        == "route boundary Big 2/Still boundary requires field-block review"
    )
