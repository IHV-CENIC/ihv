"""Discover sorter media sources from an S3 object inventory."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ingestion.sorter.models import MediaSet, S3Context
from ingestion.sorter.scan.discovery_media import media_paths_from_s3_keys
from ingestion.sorter.scan.discovery_policy import discover_media_sets

_DIRECT_SOURCE_NAMES = {"i360", "m3m", "mini"}


@dataclass(frozen=True)
class _S3MediaSource:
    """Lazy S3-backed inventory for one sorter source.

    Attributes:
        name: Source prefix name used by sorter policy.
        root: Virtual source root anchoring returned media paths.
        context: S3 inventory and virtual-root configuration.
        relative_keys: Object keys relative to the configured S3 prefix.
    """

    name: str
    root: Path
    context: S3Context
    relative_keys: list[str]

    def media_files(self) -> list[Path]:
        """Convert the source's supported S3 keys into virtual media paths."""
        return media_paths_from_s3_keys(self.context, self.relative_keys)


def _relative_s3_keys(context: S3Context) -> list[str]:
    """Normalize configured S3 keys relative to the sorter prefix.

    Args:
        context: S3 discovery context containing full object keys.

    Returns:
        Nonempty relative keys in the context's inventory order.
    """

    prefix = f"{context.prefix}/" if context.prefix else ""
    return [
        relative for key in context.keys if (relative := key.removeprefix(prefix).strip("/"))
    ]


def _s3_sources(context: S3Context) -> list[_S3MediaSource]:
    """Describe source inventories beneath a configured S3 prefix.

    Args:
        context: S3 object inventory and virtual-root configuration.

    Returns:
        Lazy source inventories in deterministic source-name order.
    """

    keys = _relative_s3_keys(context)
    root = context.virtual_root
    root_name = root.name.lower()
    if root_name in _DIRECT_SOURCE_NAMES:
        return [_S3MediaSource(root.name, root, context, keys)]

    grouped: dict[str, list[str]] = {}
    for key in keys:
        grouped.setdefault(key.partition("/")[0], []).append(key)

    # A source named after the virtual root owns the entire inventory.
    return [
        _S3MediaSource(name, root, context, keys)
        if name.lower() == root_name
        else _S3MediaSource(name, root / name, context, group)
        for name, group in sorted(grouped.items())
    ]


def discover_s3_media_sets(
    context: S3Context,
    max_sets: int = 0,
    include_sources: set[str] | None = None,
) -> list[MediaSet]:
    """Discover media sets from an S3 object inventory.

    Args:
        context: S3-backed discovery context.
        max_sets: Maximum number of sets to return, or ``0`` for no limit.
        include_sources: Optional lowercase source-name filter.

    Returns:
        Discovered media sets in source order.
    """

    return discover_media_sets(
        _s3_sources(context),
        max_sets=max_sets,
        include_sources=include_sources,
    )


__all__ = ["discover_s3_media_sets"]
