"""Regression tests for the promoted developer emoji checker."""

from __future__ import annotations

import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(str(REPO_ROOT / "scripts" / "dev" / "check_emojis.py"))

DEFAULT_EXTENSIONS = SCRIPT_GLOBALS["DEFAULT_EXTENSIONS"]
DEFAULT_IGNORE_PATH_PATTERNS = SCRIPT_GLOBALS["DEFAULT_IGNORE_PATH_PATTERNS"]
DEFAULT_SKIP_DIRS = SCRIPT_GLOBALS["DEFAULT_SKIP_DIRS"]
find_emoji_matches = SCRIPT_GLOBALS["find_emoji_matches"]
normalize_scan_paths = SCRIPT_GLOBALS["normalize_scan_paths"]
SMILE = "\N{SLIGHTLY SMILING FACE}"


def test_find_emoji_matches_ignores_historical_changelog_by_default(tmp_path: Path) -> None:
    """Skip the intentional changelog history note while still reporting real matches."""
    (tmp_path / "CHANGELOG.md").write_text(
        f"Removed {SMILE} from scripts\n",
        encoding="utf-8",
    )
    (tmp_path / "notes.md").write_text(
        f"Investigate {SMILE} in docs\n",
        encoding="utf-8",
    )

    matches = find_emoji_matches(
        normalize_scan_paths(tmp_path, []),
        root=tmp_path,
        extensions=DEFAULT_EXTENSIONS,
        skip_dirs=set(DEFAULT_SKIP_DIRS),
        ignore_patterns=DEFAULT_IGNORE_PATH_PATTERNS,
    )

    assert [match.path.relative_to(tmp_path).as_posix() for match in matches] == ["notes.md"]
    assert matches[0].line_number == 1


def test_find_emoji_matches_respects_custom_ignore_patterns(tmp_path: Path) -> None:
    """Honor caller-supplied ignore globs for reusable targeted scans."""
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "status.md").write_text(f"Status {SMILE}\n", encoding="utf-8")
    (tmp_path / "todo.md").write_text(f"TODO {SMILE}\n", encoding="utf-8")

    matches = find_emoji_matches(
        normalize_scan_paths(tmp_path, []),
        root=tmp_path,
        extensions=DEFAULT_EXTENSIONS,
        skip_dirs=set(DEFAULT_SKIP_DIRS),
        ignore_patterns=DEFAULT_IGNORE_PATH_PATTERNS + ("docs/*.md",),
    )

    assert [match.path.relative_to(tmp_path).as_posix() for match in matches] == ["todo.md"]
