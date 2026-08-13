"""Discover emoji matches in repository-owned text files.

This module owns the immutable scan contract, default repository policy, deterministic file
discovery, and text matching used by the developer CLI. Terminal argument parsing and result
rendering remain in :mod:`scripts.dev.check_emojis`.
"""

from __future__ import annotations

import fnmatch
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

_EMOJI_RE = re.compile(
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
DEFAULT_SKIP_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "__pycache__",
        "env",
        "node_modules",
        "qdrant_storage",
        "venv",
        "_vendor",
    }
)
DEFAULT_IGNORE_PATH_PATTERNS = ("CHANGELOG.md",)


@dataclass(frozen=True)
class EmojiMatch:
    """Describe one emoji match found while scanning a text file.

    Attributes:
        path: Absolute or caller-provided path to the scanned file.
        line_number: One-based line number containing the emoji.
        line_text: Matched line with trailing whitespace removed.
    """

    path: Path
    line_number: int
    line_text: str


@dataclass(frozen=True)
class EmojiScanRequest:
    """Configure one deterministic repository text scan.

    Relative paths are resolved from ``root``. An empty ``paths`` tuple selects the root
    itself. All collection fields are immutable so one request can be safely reused by tests
    and other developer tooling.

    Attributes:
        root: Repository root used to resolve paths and render diagnostics.
        paths: Files or directories to scan, in caller-provided order.
        extensions: File suffixes eligible for scanning.
        skip_dirs: Directory basenames pruned from recursive scans.
        ignore_patterns: Root-relative or basename globs excluded from scanning.
    """

    root: Path
    paths: tuple[Path, ...] = ()
    extensions: tuple[str, ...] = DEFAULT_EXTENSIONS
    skip_dirs: frozenset[str] = DEFAULT_SKIP_DIRS
    ignore_patterns: tuple[str, ...] = DEFAULT_IGNORE_PATH_PATTERNS


@dataclass(frozen=True)
class EmojiScanResult:
    """Contain matches and non-fatal filesystem warnings from one scan.

    Attributes:
        matches: Emoji matches in deterministic file and line order.
        warnings: Read or path diagnostics for the CLI to render to standard error.
    """

    matches: tuple[EmojiMatch, ...]
    warnings: tuple[str, ...]


def display_path(path: Path, *, root: Path) -> str:
    """Render a path relative to the configured repository root when possible.

    Args:
        path: File path to display.
        root: Repository root used as the relative display anchor.

    Returns:
        A POSIX-style path relative to ``root`` when ``path`` is inside the repository,
        otherwise the original path rendered in POSIX form.
    """

    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _normalized_paths(request: EmojiScanRequest) -> tuple[Path, ...]:
    """Resolve request paths relative to the configured root.

    Args:
        request: Immutable scan paths and repository root.

    Returns:
        The root for a default scan, or resolved scan paths preserving caller order.
    """

    if not request.paths:
        return (request.root,)
    return tuple(path if path.is_absolute() else request.root / path for path in request.paths)


def _path_is_ignored(path: Path, request: EmojiScanRequest) -> bool:
    """Return whether one path matches the request's ignore policy.

    Args:
        path: File path to test.
        request: Repository root and configured ignore globs.

    Returns:
        ``True`` when a glob matches the root-relative path or basename.
    """

    relative = display_path(path, root=request.root)
    return any(
        fnmatch.fnmatch(relative, pattern) or fnmatch.fnmatch(path.name, pattern)
        for pattern in request.ignore_patterns
    )


def _candidate_files(
    request: EmojiScanRequest,
    warnings: list[str],
) -> Iterator[Path]:
    """Yield eligible files and append non-fatal path warnings.

    Args:
        request: File selection, extension, directory, and ignore policy.
        warnings: Mutable result buffer for missing paths.

    Yields:
        Candidate files in deterministic traversal order.
    """

    allowed_extensions = set(request.extensions)
    for scan_path in _normalized_paths(request):
        if not scan_path.exists():
            warnings.append(f"WARN: path does not exist: {scan_path}")
            continue
        if scan_path.is_file():
            if scan_path.suffix in allowed_extensions and not _path_is_ignored(
                scan_path, request
            ):
                yield scan_path
            continue

        for current_root, dir_names, file_names in os.walk(scan_path):
            dir_names[:] = sorted(name for name in dir_names if name not in request.skip_dirs)
            current_dir = Path(current_root)
            for file_name in sorted(file_names):
                file_path = current_dir / file_name
                if file_path.suffix not in allowed_extensions:
                    continue
                if _path_is_ignored(file_path, request):
                    continue
                yield file_path


def scan_for_emojis(request: EmojiScanRequest) -> EmojiScanResult:
    """Find every emoji match selected by one scan request.

    Files that cannot be read and paths that do not exist become warnings rather than aborting
    a multi-path scan. The function does not write to the terminal; callers decide how to
    render both result collections.

    Args:
        request: Immutable path selection and scan policy.

    Returns:
        Deterministically ordered matches and non-fatal filesystem warnings.
    """

    matches: list[EmojiMatch] = []
    warnings: list[str] = []
    for file_path in _candidate_files(request, warnings):
        try:
            lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError as exc:
            warnings.append(
                f"WARN: could not read {display_path(file_path, root=request.root)}: {exc}"
            )
            continue
        for index, line in enumerate(lines, start=1):
            if _EMOJI_RE.search(line):
                matches.append(EmojiMatch(file_path, index, line.rstrip()))
    return EmojiScanResult(tuple(matches), tuple(warnings))


__all__ = [
    "DEFAULT_EXTENSIONS",
    "DEFAULT_IGNORE_PATH_PATTERNS",
    "DEFAULT_SKIP_DIRS",
    "EmojiMatch",
    "EmojiScanRequest",
    "EmojiScanResult",
    "display_path",
    "scan_for_emojis",
]
