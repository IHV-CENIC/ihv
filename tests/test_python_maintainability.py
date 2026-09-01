"""Tests for the reusable Python maintainability audit."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from scripts.dev import audit_python_maintainability as command
from scripts.dev.python_maintainability import analyze_python_files, render_report


def _write(path: Path, source: str) -> Path:
    """Write one synthetic source module and return its path."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    return path


def test_analysis_reports_duplicates_wrappers_similarity_and_fan_in(tmp_path: Path) -> None:
    """Keep all four promoted scratch analyses on one deterministic owner."""

    left = _write(
        tmp_path / "pkg" / "left.py",
        '''def duplicate_left():
    """A distinct docstring must not hide an identical body."""
    value = 1
    return value

def similar(value):
    first = value + 1
    second = first * 2
    third = second - 3
    fourth = third + 4
    fifth = fourth * 5
    sixth = fifth - 6
    seventh = sixth + 7
    return seventh
''',
    )
    right = _write(
        tmp_path / "pkg" / "right.py",
        '''def duplicate_right():
    """Another docstring."""
    value = 1
    return value

def similar(value):
    first = value + 1
    second = first * 2
    third = second - 6
    fourth = third + 4
    fifth = fourth * 5
    sixth = fifth - 6
    seventh = sixth + 7
    return seventh
''',
    )
    consumer = _write(
        tmp_path / "pkg" / "consumer.py",
        """import pkg.left

def wrapper():
    return pkg.left.duplicate_left()
""",
    )

    report = analyze_python_files(
        tmp_path,
        [left, right, consumer],
        large_module_lines=1,
        similarity_threshold=0.8,
    )

    assert [[item.name for item in group] for group in report.duplicate_groups] == [
        ["duplicate_left", "duplicate_right"]
    ]
    assert [(pair.left.name, pair.right.name) for pair in report.similar_pairs] == [
        ("similar", "similar")
    ]
    assert [(item.path, item.name) for item in report.forwarders] == [
        (Path("pkg/consumer.py"), "wrapper")
    ]
    modules = {item.path: item for item in report.modules}
    assert modules[Path("pkg/left.py")].importer_count == 1
    assert modules[Path("pkg/right.py")].importer_count == 0
    assert report.parse_failures == ()

    rendered = render_report(report)
    assert "exact_duplicate_groups=1" in rendered
    assert "same_name_similarity_candidates=1" in rendered
    assert "forwarding_candidates=1" in rendered
    assert "large_module_fan_in=3" in rendered


def test_analysis_reports_invalid_tracked_source(tmp_path: Path) -> None:
    """Make parse failures visible instead of silently skipping tracked source."""

    invalid = _write(tmp_path / "broken.py", "def invalid(:\n")

    report = analyze_python_files(tmp_path, [invalid])

    assert report.function_count == 0
    assert report.parse_failures[0][0] == Path("broken.py")
    assert "invalid syntax" in report.parse_failures[0][1]


def test_command_uses_tracked_paths_and_propagates_parse_failure(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    """Keep the command package-oriented and fail closed on invalid tracked Python."""

    valid = _write(tmp_path / "valid.py", "def valid():\n    return 1\n")
    invalid = _write(tmp_path / "invalid.py", "def invalid(:\n")
    monkeypatch.setattr(
        command,
        "_tracked_python_paths",
        lambda _root, *, include_tests: [valid, invalid],
    )

    assert command.main(["--root", str(tmp_path)]) == 1
    output = capsys.readouterr().out
    assert "production_functions=1" in output
    assert "parse_failures=1" in output
    assert "invalid.py" in output


def test_tracked_python_paths_ignore_deleted_worktree_entries(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Keep staged or unstaged module retirement out of parse-failure evidence."""

    valid = _write(tmp_path / "valid.py", "def valid():\n    return 1\n")
    monkeypatch.setattr(
        command.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout=b"valid.py\0deleted.py\0"),
    )

    assert command._tracked_python_paths(tmp_path, include_tests=False) == [valid]
