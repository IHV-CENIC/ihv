"""Render or apply already validated source changes for repository editing commands."""

from collections.abc import Sequence
import difflib
from pathlib import Path


def output_source_changes(changes: Sequence[tuple[Path, str, str]], *, apply: bool) -> None:
    """Print ordered unified diffs or write UTF-8 replacements, then print the count.

    Args:
        changes: Validated path, original text, and replacement text tuples, in order.
            Callers must finish validation and omit unchanged files before calling.
        apply: Write replacements when true; otherwise print previews without writes.

    Raises:
        OSError: A file write fails. Earlier writes are not rolled back, and no final
            count is printed after failure.
    """
    for path, before, after in changes:
        if apply:
            path.write_text(after, encoding="utf-8")
        else:
            print(
                "".join(
                    difflib.unified_diff(
                        before.splitlines(True),
                        after.splitlines(True),
                        fromfile=str(path),
                        tofile=str(path),
                    )
                ),
                end="",
            )
    print(f"{'Updated' if apply else 'Would update'} {len(changes)} files")
