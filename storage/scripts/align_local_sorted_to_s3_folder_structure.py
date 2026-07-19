"""Parse captured folder-structure listings for sorted-storage alignment."""

from __future__ import annotations

from pathlib import Path

from .align_local_sorted_to_s3_inventory import ObjectEntry, should_ignore


def list_folder_structure_entries(path: Path, *, include_hidden: bool) -> list[ObjectEntry]:
    """Parse a `find | sed` folder structure capture into file entries.

    Args:
        path: Captured `folder_structure.txt` file to parse.
        include_hidden: Whether ignored macOS/helper files should be retained.

    Returns:
        Object entries relative to the captured root. Captured entries do not carry real file
        sizes, so each returned entry has size `0`.
    """

    items: list[tuple[int, str]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parsed = parse_folder_structure_line(line)
        if parsed is not None:
            items.append(parsed)

    entries: list[ObjectEntry] = []
    stack: list[str] = []
    for index, (depth, name) in enumerate(items):
        if depth == 0:
            stack = []
            continue
        stack = stack[: depth - 1]
        next_depth = items[index + 1][0] if index + 1 < len(items) else 0
        is_directory = next_depth > depth
        relative = "/".join([*stack, name])
        if is_directory:
            stack.append(name)
            continue
        if should_ignore(relative, include_hidden=include_hidden):
            continue
        entries.append(ObjectEntry(relative, 0))
    return entries


def parse_folder_structure_line(line: str) -> tuple[int, str] | None:
    """Parse one visual folder-tree line into depth and path segment.

    Args:
        line: One line from a `folder_structure.txt` capture.

    Returns:
        A `(depth, name)` tuple, or `None` when the line is not part of the visual tree.
    """

    if line == ".":
        return 0, "."
    marker = "____"
    marker_index = line.rfind(marker)
    if marker_index < 0:
        return None
    return line[:marker_index].count("|"), line[marker_index + len(marker) :]


__all__ = [
    "list_folder_structure_entries",
    "parse_folder_structure_line",
]
