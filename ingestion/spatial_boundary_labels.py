"""Recognize policy-specific names inside an already typed UgCS route category."""

from __future__ import annotations

import re

_BIG_ROUTE_BOUNDARY_RE = re.compile(r"^big\s*\d+\b")


def is_big_route_boundary(route_boundary_id: str) -> bool:
    """Return whether a typed UgCS route ID is one of the Big-number envelopes."""

    return bool(_BIG_ROUTE_BOUNDARY_RE.match(route_boundary_id.strip().lower()))


__all__ = ["is_big_route_boundary"]
