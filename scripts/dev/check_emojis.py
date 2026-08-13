"""Run the repository emoji scanner and render terminal diagnostics."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from scripts.dev.emoji_scan import DEFAULT_EXTENSIONS as _DEFAULT_EXTENSIONS
from scripts.dev.emoji_scan import (
    DEFAULT_IGNORE_PATH_PATTERNS as _DEFAULT_IGNORE_PATH_PATTERNS,
)
from scripts.dev.emoji_scan import DEFAULT_SKIP_DIRS as _DEFAULT_SKIP_DIRS
from scripts.dev.emoji_scan import EmojiScanRequest as _EmojiScanRequest
from scripts.dev.emoji_scan import display_path as _display_path
from scripts.dev.emoji_scan import scan_for_emojis as _scan_for_emojis

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI flags for the emoji scanner.

    Args:
        argv: Optional argument vector for tests or embedded callers. ``None`` reads from the
            current process arguments.

    Returns:
        Parsed scan paths, root, extension filters, and ignore settings.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Files or directories to scan relative to --root (default: the repository root)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=_REPO_ROOT,
        help="Repository root used for default scanning and relative path display",
    )
    parser.add_argument(
        "--extension",
        action="append",
        default=None,
        help="File extension to include (repeatable). Defaults to common source/docs files.",
    )
    parser.add_argument(
        "--ignore-path",
        action="append",
        default=None,
        help="Relative glob pattern to ignore (repeatable).",
    )
    parser.add_argument(
        "--no-default-ignores",
        action="store_true",
        help="Scan without the built-in ignore patterns such as CHANGELOG.md.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the emoji scan and return a process-style exit code.

    Args:
        argv: Optional argument vector for tests or embedded callers. ``None`` reads from the
            current process arguments.

    Returns:
        ``0`` when no emojis are found, otherwise ``1`` after printing every match.
    """

    args = _parse_args(argv)
    root = args.root.resolve()
    ignore_patterns = (
        () if args.no_default_ignores else _DEFAULT_IGNORE_PATH_PATTERNS
    ) + tuple(args.ignore_path or ())
    request = _EmojiScanRequest(
        root=root,
        paths=tuple(args.paths),
        extensions=tuple(args.extension or _DEFAULT_EXTENSIONS),
        skip_dirs=_DEFAULT_SKIP_DIRS,
        ignore_patterns=ignore_patterns,
    )
    result = _scan_for_emojis(request)

    for warning in result.warnings:
        print(warning, file=sys.stderr)
    if not result.matches:
        print("No emojis found in project files.")
        return 0

    for match in result.matches:
        path = _display_path(match.path, root=root)
        print(f"{path}:{match.line_number}: {match.line_text}")
    return 1


__all__ = ["main"]


if __name__ == "__main__":
    raise SystemExit(main())
