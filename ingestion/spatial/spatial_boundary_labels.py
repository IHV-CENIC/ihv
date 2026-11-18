"""Resolve boundary identities, display labels, and filesystem aliases."""

from __future__ import annotations

import re
import json
from pathlib import Path

_BOUNDARY_ALIASES: dict[str, dict[str, dict[str, str]]] = json.loads(
    (
        Path(__file__).resolve().parents[2] / "ingestion/config/boundary_aliases.json"
    ).read_text()
)
_ROUTE_ALIASES = _BOUNDARY_ALIASES["routes"]
_BLOCK_ALIASES = _BOUNDARY_ALIASES["blocks"]
_CANONICAL_BLOCKS = {
    value.casefold(): canonical
    for canonical, alias in _BLOCK_ALIASES.items()
    for value in (canonical, alias["display"], alias["path"], alias["path"].replace("-", "_"))
}
_CANONICAL_ROUTES = {
    value.casefold(): canonical
    for canonical, alias in _ROUTE_ALIASES.items()
    for value in (canonical, alias["display"], alias["path"], alias["path"].replace("-", "_"))
}


def canonical_block_id(value: str) -> str:
    """Resolve a block folder alias without changing the vineyard boundary identity."""

    return _CANONICAL_BLOCKS.get(value.strip().casefold(), value.strip())


def block_alias(value: str) -> str:
    """Return the display alias for a known multiword vineyard block."""

    canonical = canonical_block_id(value)
    return _BLOCK_ALIASES.get(canonical, {}).get("display", canonical)


def block_directory_name(value: str) -> str:
    """Return the filesystem alias for a canonical block or display label."""

    canonical = canonical_block_id(value)
    return _BLOCK_ALIASES.get(canonical, {}).get("path", canonical)


def canonical_route_boundary_id(value: str) -> str:
    """Resolve a sorting alias while preserving unknown canonical route IDs."""

    return _CANONICAL_ROUTES.get(value.strip().casefold(), value.strip())


def route_boundary_alias(value: str) -> str:
    """Return the display alias for a canonical or aliased route ID."""

    canonical = canonical_route_boundary_id(value)
    return _ROUTE_ALIASES.get(canonical, {}).get("display", canonical)


def route_directory_name(value: str) -> str:
    """Return the filesystem alias for a canonical route or display label."""

    canonical = canonical_route_boundary_id(value)
    return _ROUTE_ALIASES.get(canonical, {}).get("path", canonical)


def route_boundary_metadata(value: str) -> dict[str, str]:
    """Keep canonical geometry identity together with its sorting and display alias."""

    return {
        "route_boundary_id": canonical_route_boundary_id(value),
        "route_alias": route_boundary_alias(value),
    }


_BIG_ROUTE_BOUNDARY_RE = re.compile(r"^big\s*\d+\b")


def is_big_route_boundary(route_boundary_id: str) -> bool:
    """Return whether a typed UgCS route ID is one of the Big-number envelopes."""

    canonical = canonical_route_boundary_id(route_boundary_id)
    return bool(_BIG_ROUTE_BOUNDARY_RE.match(canonical.lower()))


__all__ = [
    "is_big_route_boundary",
    "canonical_block_id",
    "block_alias",
    "block_directory_name",
    "route_directory_name",
    "canonical_route_boundary_id",
    "route_boundary_alias",
    "route_boundary_metadata",
]
