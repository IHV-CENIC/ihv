"""Classify vineyard field-block and UgCS route-boundary labels."""

from __future__ import annotations

import re

FIELD_BLOCK_KIND = "field_block"
ROUTE_BOUNDARY_KIND = "route_boundary"
_BIG_ROUTE_BOUNDARY_RE = re.compile(r"^big\s*\d+\b")


def boundary_kind(block_id: str) -> str:
    """Return the coarse boundary kind for a field or UgCS route label."""

    normalized = block_id.strip().lower()
    if normalized.endswith(" boundary"):
        return ROUTE_BOUNDARY_KIND
    return FIELD_BLOCK_KIND


def is_route_boundary(block_id: str) -> bool:
    """Return whether a boundary label represents a UgCS route-style boundary."""

    return boundary_kind(block_id) == ROUTE_BOUNDARY_KIND


def is_big_route_boundary(block_id: str) -> bool:
    """Return whether a boundary label is one of the Big-number flight boundaries."""

    return is_route_boundary(block_id) and bool(
        _BIG_ROUTE_BOUNDARY_RE.match(block_id.strip().lower())
    )


__all__ = [
    "FIELD_BLOCK_KIND",
    "ROUTE_BOUNDARY_KIND",
    "boundary_kind",
    "is_big_route_boundary",
    "is_route_boundary",
]
