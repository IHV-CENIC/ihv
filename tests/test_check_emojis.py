"""Regression tests for the promoted developer emoji checker."""

from __future__ import annotations

from pathlib import Path

from scripts.dev.check_emojis import (
    DEFAULT_EXTENSIONS,
    DEFAULT_IGNORE_PATH_PATTERNS,
    DEFAULT_SKIP_DIRS,
    find_emoji_matches,
    main,
    normalize_scan_paths,
)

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
    (tmp_path / "notes.md").write_text(f"Note {SMILE}\n", encoding="utf-8")

    matches = find_emoji_matches(
        normalize_scan_paths(tmp_path, []),
        root=tmp_path,
        extensions=DEFAULT_EXTENSIONS,
        skip_dirs=set(DEFAULT_SKIP_DIRS),
        ignore_patterns=DEFAULT_IGNORE_PATH_PATTERNS + ("docs/*.md",),
    )

    assert [match.path.relative_to(tmp_path).as_posix() for match in matches] == ["notes.md"]


def test_main_accepts_explicit_argv(tmp_path: Path, capsys) -> None:
    """Run the CLI path without mutating process-level argv."""

    (tmp_path / "notes.md").write_text(f"Investigate {SMILE}\n", encoding="utf-8")

    exit_code = main(["--root", str(tmp_path), "notes.md"])

    assert exit_code == 1
    assert capsys.readouterr().out == f"notes.md:1: Investigate {SMILE}\n"
