"""Regression tests for reusable emoji scan policy and filesystem matching."""

from __future__ import annotations

from pathlib import Path

from scripts.dev.emoji_scan import EmojiScanRequest, scan_for_emojis

SMILE = "\N{SLIGHTLY SMILING FACE}"


def test_scan_ignores_historical_changelog_by_default(tmp_path: Path) -> None:
    """Skip the intentional changelog note while still reporting real matches."""

    (tmp_path / "CHANGELOG.md").write_text(
        f"Removed {SMILE} from scripts\n",
        encoding="utf-8",
    )
    (tmp_path / "notes.md").write_text(
        f"Investigate {SMILE} in docs\n",
        encoding="utf-8",
    )

    result = scan_for_emojis(EmojiScanRequest(root=tmp_path))

    assert [match.path.relative_to(tmp_path).as_posix() for match in result.matches] == [
        "notes.md"
    ]
    assert result.matches[0].line_number == 1
    assert result.warnings == ()


def test_scan_respects_custom_ignore_patterns(tmp_path: Path) -> None:
    """Honor caller-supplied ignore globs for reusable targeted scans."""

    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "status.md").write_text(f"Status {SMILE}\n", encoding="utf-8")
    (tmp_path / "notes.md").write_text(f"Note {SMILE}\n", encoding="utf-8")
    request = EmojiScanRequest(root=tmp_path, ignore_patterns=("docs/*.md",))

    result = scan_for_emojis(request)

    assert [match.path.relative_to(tmp_path).as_posix() for match in result.matches] == [
        "notes.md"
    ]


def test_scan_prunes_configured_directories_and_filters_extensions(tmp_path: Path) -> None:
    """Apply directory and extension policy before reading candidate files."""

    skipped_dir = tmp_path / "generated"
    skipped_dir.mkdir()
    (skipped_dir / "hidden.md").write_text(f"Hidden {SMILE}\n", encoding="utf-8")
    (tmp_path / "binary.bin").write_text(f"Binary {SMILE}\n", encoding="utf-8")
    (tmp_path / "visible.txt").write_text(f"Visible {SMILE}\n", encoding="utf-8")
    request = EmojiScanRequest(root=tmp_path, skip_dirs=frozenset({"generated"}))

    result = scan_for_emojis(request)

    assert [match.path.name for match in result.matches] == ["visible.txt"]


def test_scan_returns_missing_path_warnings_without_terminal_output(
    tmp_path: Path,
    capsys,
) -> None:
    """Return filesystem diagnostics without coupling the scan owner to the terminal."""

    request = EmojiScanRequest(root=tmp_path, paths=(Path("missing.md"),))

    result = scan_for_emojis(request)

    assert result.matches == ()
    assert result.warnings == (f"WARN: path does not exist: {tmp_path / 'missing.md'}",)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""
