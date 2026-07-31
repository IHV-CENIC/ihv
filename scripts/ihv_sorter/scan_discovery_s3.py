"""Discover sorter media sources from an S3 object inventory."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from scripts.ihv_sorter.models import MediaSet, S3Context
from scripts.ihv_sorter.scan_discovery_media import media_paths_from_s3_keys
from scripts.ihv_sorter.scan_discovery_policy import discover_media_sets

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
    relative_keys: tuple[str, ...]

    def media_files(self) -> list[Path]:
        """Convert the source's supported S3 keys into virtual media paths."""
        return media_paths_from_s3_keys(self.context, list(self.relative_keys))


def _relative_s3_keys(context: S3Context) -> list[str]:
    """Normalize configured S3 keys relative to the sorter prefix.

    Args:
        context: S3 discovery context containing full object keys.

    Returns:
        Nonempty relative keys in the context's inventory order.
    """

    prefix_with_slash = f"{context.prefix}/" if context.prefix else ""
    relative_keys: list[str] = []
    for key in context.keys:
        if prefix_with_slash and key.startswith(prefix_with_slash):
            relative_key = key[len(prefix_with_slash) :]
        else:
            relative_key = key
        relative_key = relative_key.strip("/")
        if relative_key:
            relative_keys.append(relative_key)
    return relative_keys


def _s3_sources(context: S3Context) -> list[_S3MediaSource]:
    """Describe source inventories beneath a configured S3 prefix.

    Args:
        context: S3 object inventory and virtual-root configuration.

    Returns:
        Lazy source inventories in deterministic source-name order.
    """

    relative_keys = _relative_s3_keys(context)
    root_name = context.virtual_root.name
    root_name_lower = root_name.lower()
    if root_name_lower in _DIRECT_SOURCE_NAMES:
        source_names = [root_name]
    else:
        source_names = sorted({key.split("/", 1)[0] for key in relative_keys})

    sources: list[_S3MediaSource] = []
    for source_name in source_names:
        source_is_root = root_name_lower == source_name.lower()
        if source_is_root:
            source_keys = relative_keys
            source_root = context.virtual_root
        else:
            source_prefix = f"{source_name}/"
            source_keys = [
                key
                for key in relative_keys
                if key == source_name or key.startswith(source_prefix)
            ]
            source_root = context.virtual_root / source_name
        sources.append(
            _S3MediaSource(
                name=source_name,
                root=source_root,
                context=context,
                relative_keys=tuple(source_keys),
            )
        )
    return sources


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
