"""Keep raw media and processing outputs in matching, canonical set trees."""

from __future__ import annotations

from ingestion.spatial.spatial_boundary_labels import (
    block_directory_name,
    route_directory_name,
)


def canonical_set_path(value: str) -> str:
    """Normalize boundary folders without changing capture dates or set names.

    Args:
        value: Set path relative to a raw or published root.

    Returns:
        The same set path with canonical boundary directory names.

    Raises:
        ValueError: If the path is empty, absolute, or contains unsafe components.
    """
    parts = value.rstrip("/").split("/")
    if any(part in {"", ".", ".."} or any(c in part for c in "\r\n") for part in parts):
        raise ValueError("Media set path contains unsafe components")
    if len(parts) > 1 and parts[0] in {"BLOCKS", "UGCS"}:
        resolve = block_directory_name if parts[0] == "BLOCKS" else route_directory_name
        boundaries = parts[1].split("+")
        if any(not boundary.strip() for boundary in boundaries):
            raise ValueError("Media set boundary must not be empty")
        parts[1] = "+".join(sorted({resolve(b) for b in boundaries}, key=str.casefold))
    return "/".join(parts)


def published_set_prefix(source_prefix: str) -> str:
    """Map a sorted raw set to its matching processing-output prefix.

    Args:
        source_prefix: Canonical raw-set key beneath ``IHV/SORTED``.

    Returns:
        Output key beneath ``IHV/PUBLISHED``, with no product-first hierarchy.

    Raises:
        ValueError: If the input does not identify a sorted raw set.
    """
    if not source_prefix.startswith("IHV/SORTED/"):
        raise ValueError("Processing output requires a sorted source prefix")
    relative = canonical_set_path(source_prefix.removeprefix("IHV/SORTED/"))
    if relative.split("/", 1)[0] == "MISSIONS":
        raise ValueError("Processing output requires a reviewed boundary assignment")
    return "IHV/PUBLISHED/" + relative
