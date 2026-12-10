"""List the local sorted-storage files for pre-upload prefix alignment."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from storage.s3.s3_object_metadata import (
    is_ignored_s3_object_path as _is_ignored_s3_object_path,
)


@dataclass(frozen=True)
class ObjectEntry:
    """One local file entry relative to the canonical SORTED root."""

    relative_path: str


def list_local_entries(root: Path) -> list[ObjectEntry]:
    """Scan the local BLOCKS tree into relative file entries."""

    entries: list[ObjectEntry] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if _is_ignored_s3_object_path(relative):
            continue
        entries.append(ObjectEntry(relative))
    return entries
