"""Regression tests for the developer emoji-check command boundary."""

from __future__ import annotations

from pathlib import Path

from scripts.dev import check_emojis

SMILE = "\N{SLIGHTLY SMILING FACE}"


def test_cli_exposes_only_main() -> None:
    """Keep scan contracts out of the terminal adapter's public surface."""

    assert check_emojis.__all__ == ["main"]
    for moved_name in (
        "DEFAULT_EXTENSIONS",
        "DEFAULT_IGNORE_PATH_PATTERNS",
        "DEFAULT_SKIP_DIRS",
        "EmojiMatch",
        "EmojiScanRequest",
        "EmojiScanResult",
        "display_path",
        "find_emoji_matches",
        "normalize_scan_paths",
        "parse_args",
        "scan_for_emojis",
    ):
        assert moved_name not in check_emojis.__dict__


def test_main_accepts_explicit_argv(tmp_path: Path, capsys) -> None:
    """Run the CLI path without mutating process-level arguments."""

    (tmp_path / "notes.md").write_text(f"Investigate {SMILE}\n", encoding="utf-8")

    exit_code = check_emojis.main(["--root", str(tmp_path), "notes.md"])

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == f"notes.md:1: Investigate {SMILE}\n"
    assert captured.err == ""


def test_main_renders_nonfatal_warnings_to_stderr(tmp_path: Path, capsys) -> None:
    """Render scan diagnostics separately while retaining a successful empty result."""

    exit_code = check_emojis.main(["--root", str(tmp_path), "missing.md"])

    assert exit_code == 0
    captured = capsys.readouterr()
    assert captured.out == "No emojis found in project files.\n"
    assert captured.err == f"WARN: path does not exist: {tmp_path / 'missing.md'}\n"
