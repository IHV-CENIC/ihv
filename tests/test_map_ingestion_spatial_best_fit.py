"""Tests for spatial best-fit policy helpers."""

from __future__ import annotations

from map.ingestion.spatial_best_fit import (
    best_fit_suggestion,
    build_best_fit_analysis,
    is_weak_route_boundary_best_fit,
    preferred_point_boundary,
)


def test_build_best_fit_prefers_dominant_field_over_route_boundary() -> None:
    """Overlapping route boundaries should not hide strong field-block evidence."""

    best_fit = build_best_fit_analysis(
        {
            "Big 1/Still boundary": 8,
            "H5": 8,
        },
        point_count=8,
    )

    assert best_fit is not None
    assert best_fit["block_id"] == "H5"
    assert best_fit["boundary_kind"] == "field_block"
    assert best_fit["confidence"] == "high"


def test_best_fit_suggestion_uses_only_strong_named_best_fit() -> None:
    """Low-confidence or blank best-fit payloads keep the assignment fallback."""

    assert (
        best_fit_suggestion(
            {
                "block_id": "Big 1/Still boundary",
                "boundary_kind": "route_boundary",
                "confidence": "medium",
            },
            "H5",
        )
        == "Big 1/Still boundary"
    )
    assert (
        best_fit_suggestion(
            {
                "block_id": "Big 1/Still boundary",
                "boundary_kind": "route_boundary",
                "confidence": "low",
            },
            "H5",
        )
        == "H5"
    )
    assert best_fit_suggestion({"block_id": " ", "confidence": "high"}, "H5") == "H5"
    assert best_fit_suggestion(None, "H5") == "H5"


def test_is_weak_route_boundary_best_fit_requires_matching_low_confidence_route() -> None:
    """Only a low-confidence route-boundary fit for the same block is weak."""

    best_fit = {
        "block_id": "Big 2/Still boundary",
        "boundary_kind": "route_boundary",
        "confidence": "low",
    }

    assert is_weak_route_boundary_best_fit(best_fit, "Big 2/Still boundary") is True
    assert is_weak_route_boundary_best_fit(best_fit, "H5") is False
    assert (
        is_weak_route_boundary_best_fit(
            {**best_fit, "boundary_kind": "field_block"},
            "Big 2/Still boundary",
        )
        is False
    )
    assert (
        is_weak_route_boundary_best_fit(
            {**best_fit, "confidence": "medium"},
            "Big 2/Still boundary",
        )
        is False
    )
    assert is_weak_route_boundary_best_fit(None, "Big 2/Still boundary") is False


def test_preferred_point_boundary_keeps_field_blocks_before_routes() -> None:
    """Point sectioning should prefer field blocks over overlapping route boundaries."""

    assert preferred_point_boundary(["Big 1/Still boundary", "H5"]) == "H5"
    assert preferred_point_boundary(["Big 1/Still boundary"]) == "Big 1/Still boundary"
    assert preferred_point_boundary([]) is None
