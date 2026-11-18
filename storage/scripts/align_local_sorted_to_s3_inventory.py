"""Load local and S3 inventories for local sorted-storage alignment."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import storage.s3.s3_cli as _s3_cli
from storage.s3.s3_object_metadata import (
    is_ignored_s3_object_path as _is_ignored_s3_object_path,
)

DEFAULT_S3_ROOT = "s3://ihv-cenic/IHV/SORTED/"


@dataclass(frozen=True)
class ObjectEntry:
    """One S3 object or local file entry relative to the canonical SORTED root."""

    relative_path: str
    size: int

    @property
    def name(self) -> str:
        """Return the file name used for S3/local candidate matching."""

        return PurePosixPath(self.relative_path).name


def resolve_sorted_root(path: Path) -> Path:
    """Resolve the canonical ``IHV/SORTED`` media root from sibling paths."""

    path = path.resolve()
    if path.name == "BLOCKS":
        sorted_root = path.parent
    elif path.parent.name == "SORTED":
        sorted_root = path.parent
    elif path.name == "IHV-UPLOAD":
        sorted_root = path.parent / "IHV" / "SORTED"
    elif path.name == "IHV":
        sorted_root = path / "SORTED"
    elif path.name == "SORTED":
        sorted_root = path
    else:
        sorted_root = path / "IHV" / "SORTED"
    if sorted_root.is_dir():
        return sorted_root
    return path


def list_s3_entries(
    aws_bin: str,
    bucket: str,
    prefix: str,
    *,
    endpoint_url: str | None,
    profile: str | None,
) -> list[ObjectEntry]:
    """List S3 objects under the sorted root as relative object entries."""

    objects = _s3_cli.list_s3_objects(
        bucket,
        prefix,
        endpoint_url,
        executable=aws_bin,
        profile=profile,
    )
    return object_entries_from_s3_objects(objects, prefix)


def object_entries_from_s3_objects(
    objects: Iterable[object],
    prefix: str,
) -> list[ObjectEntry]:
    """Extract sorted-root entries from shared raw S3 objects.

    Args:
        objects: Raw object dictionaries from the shared paginated listing owner.
        prefix: S3 root prefix that entries must live under.

    Returns:
        Object entries relative to `prefix`, excluding folder markers and out-of-root keys.
    """

    entries: list[ObjectEntry] = []
    for item in objects:
        if not isinstance(item, dict):
            continue
        key = str(item.get("Key") or "")
        if key.endswith("/") or not key.startswith(prefix):
            continue
        relative = key[len(prefix) :]
        size = int(item.get("Size") or 0)
        if _is_ignored_s3_object_path(relative):
            continue
        entries.append(ObjectEntry(relative, size))
    return entries


def list_local_entries(root: Path) -> list[ObjectEntry]:
    """Scan the local BLOCKS tree into relative file entries."""

    entries: list[ObjectEntry] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if _is_ignored_s3_object_path(relative):
            continue
        entries.append(ObjectEntry(relative, path.stat().st_size))
    return entries
