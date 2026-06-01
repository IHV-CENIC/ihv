#!/usr/bin/env python3
"""Scan project-owned text files for emoji characters.

The helper walks selected files or directories under a repository root, skips dependency and
cache directories, and ignores explicitly allowed paths such as the historical `CHANGELOG.md`
entry that documents removed emoji characters.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

REPO_ROOT = Path(__file__).resolve().parents[2]
EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U00002300-\U000023FF"
    r"\U0001F000-\U0001F9FF\U00002B50\U00002B55\U0001F1E0-\U0001F1FF]"
)
DEFAULT_EXTENSIONS = (
    ".cfg",
    ".md",
    ".py",
    ".rst",
    ".sh",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
)
DEFAULT_SKIP_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    "env",
    "node_modules",
    "qdrant_storage",
    "venv",
    "_vendor",
}
DEFAULT_IGNORE_PATH_PATTERNS = ("CHANGELOG.md",)


@dataclass(frozen=True)
class EmojiMatch:
    """Describe one emoji match found while scanning a text file."""

    path: Path
    line_number: int
    line_text: str


def display_path(path: Path, *, root: Path) -> str:
    """Render one path relative to the configured repository root when possible."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def path_is_ignored(path: Path, *, root: Path, ignore_patterns: Sequence[str]) -> bool:
    """Return whether one file path matches any configured ignore glob."""
    relative = display_path(path, root=root)
    return any(
        fnmatch.fnmatch(relative, pattern) or fnmatch.fnmatch(path.name, pattern)
        for pattern in ignore_patterns
    )


def normalize_scan_paths(root: Path, paths: Sequence[Path]) -> list[Path]:
    """Resolve CLI scan paths relative to the configured repository root."""
    if not paths:
        return [root]
    return [path if path.is_absolute() else root / path for path in paths]


def iter_candidate_files(
    paths: Sequence[Path],
    *,
    root: Path,
    extensions: Sequence[str],
    skip_dirs: set[str],
    ignore_patterns: Sequence[str],
) -> Iterable[Path]:
    """Yield text files under the selected paths that should be scanned for emoji."""
    allowed_extensions = set(extensions)

    for scan_path in paths:
        if not scan_path.exists():
            print(f"WARN: path does not exist: {scan_path}", file=sys.stderr)
            continue
        if scan_path.is_file():
            if scan_path.suffix in allowed_extensions and not path_is_ignored(
                scan_path,
                root=root,
                ignore_patterns=ignore_patterns,
            ):
                yield scan_path
            continue

        for current_root, dir_names, file_names in os.walk(scan_path):
            dir_names[:] = sorted(name for name in dir_names if name not in skip_dirs)
            current_dir = Path(current_root)
            for file_name in sorted(file_names):
                file_path = current_dir / file_name
                if file_path.suffix not in allowed_extensions:
                    continue
                if path_is_ignored(file_path, root=root, ignore_patterns=ignore_patterns):
                    continue
                yield file_path


def find_emoji_matches(
    paths: Sequence[Path],
    *,
    root: Path,
    extensions: Sequence[str],
    skip_dirs: set[str],
    ignore_patterns: Sequence[str],
) -> list[EmojiMatch]:
    """Return every emoji match found across the selected text files."""
    matches: list[EmojiMatch] = []
    for file_path in iter_candidate_files(
        paths,
        root=root,
        extensions=extensions,
        skip_dirs=skip_dirs,
        ignore_patterns=ignore_patterns,
    ):
        try:
            lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError as exc:
            print(
                f"WARN: could not read {display_path(file_path, root=root)}: {exc}",
                file=sys.stderr,
            )
            continue
        for index, line in enumerate(lines, start=1):
            if EMOJI_RE.search(line):
                matches.append(EmojiMatch(file_path, index, line.rstrip()))
    return matches


def parse_args() -> argparse.Namespace:
    """Parse CLI flags for the emoji scanner."""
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
        default=REPO_ROOT,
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
    return parser.parse_args()


def main() -> int:
    """Run the emoji scan and return a process-style exit code."""
    args = parse_args()
    root = args.root.resolve()
    scan_paths = normalize_scan_paths(root, args.paths)
    extensions = tuple(args.extension or DEFAULT_EXTENSIONS)

    ignore_patterns = [] if args.no_default_ignores else list(DEFAULT_IGNORE_PATH_PATTERNS)
    if args.ignore_path:
        ignore_patterns.extend(args.ignore_path)

    matches = find_emoji_matches(
        scan_paths,
        root=root,
        extensions=extensions,
        skip_dirs=set(DEFAULT_SKIP_DIRS),
        ignore_patterns=tuple(ignore_patterns),
    )
    if not matches:
        print("No emojis found in project files.")
        return 0

    for match in matches:
        print(f"{display_path(match.path, root=root)}:{match.line_number}: {match.line_text}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
