"""Tests for the reusable Python maintainability audit."""

from __future__ import annotations

from pathlib import Path

import textwrap

from dev.tools import audit_python_maintainability as command
from dev.tools.python_maintainability import (
    CrossNameThresholds,
    analyze_python_files,
    render_report,
)


def _write(path: Path, source: str) -> Path:
    """Write one synthetic source module and return its path."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    return path


def _totals_body(factor: int) -> str:
    """Return one long function body that changes only in its multiplier."""

    return textwrap.dedent(
        f"""\
        total = 0
        for item in items:
            if item.ready:
                total += item.size * {factor}
            else:
                total -= item.size
        count = len(items) + total
        return {{"total": total, "count": count, "ready": [i for i in items if i.ready]}}
        """
    )


def _owner_totals_body(items: str, item: str, totals: str, key: str) -> str:
    """Return one long function body whose value names come from the arguments."""

    return textwrap.dedent(
        f"""\
        {totals} = {{}}
        for {item} in {items}:
            if {item}.size <= 0:
                continue
            {key} = {item}.owner or "unknown"
            {totals}[{key}] = {totals}.get({key}, 0) + {item}.size
        return sorted({totals}.items(), key=lambda entry: (-entry[1], entry[0]))
        """
    )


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
from . import right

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
    assert modules[Path("pkg/right.py")].importer_count == 1
    assert modules[Path("pkg/consumer.py")].importer_count == 0
    assert report.parse_failures == ()

    rendered = render_report(report)
    assert "exact_duplicate_groups=1" in rendered
    assert "same_name_similarity_candidates=1" in rendered
    assert "forwarding_candidates=1" in rendered
    assert "large_module_fan_in=3" in rendered


def test_cross_name_pairs_skip_a_function_nested_in_the_other(tmp_path: Path) -> None:
    """Pair near-equal bodies with other names, but not a function and its inner function.

    The body of ``outer`` holds all of ``inner``, so their tokens match, but they are
    one piece of code and no shared helper can replace either.
    """

    source = _write(
        tmp_path / "pkg" / "totals.py",
        "def gather(items):\n"
        + textwrap.indent(_totals_body(2), "    ")
        + "\n\ndef collect(items):\n"
        + textwrap.indent(_totals_body(3), "    ")
        + "\n\ndef outer(items):\n    def inner(items):\n"
        + textwrap.indent(_totals_body(4), "        ")
        + "    return inner(items)\n",
    )

    report = analyze_python_files(tmp_path, [source], cross_name=CrossNameThresholds())

    pairs = {frozenset((pair.left.name, pair.right.name)) for pair in report.cross_name_pairs}
    assert frozenset({"gather", "collect"}) in pairs
    assert frozenset({"outer", "inner"}) not in pairs
    assert all(0.72 <= pair.score < 1 for pair in report.cross_name_pairs)
    assert analyze_python_files(tmp_path, [source]).cross_name_pairs == ()


def test_cross_name_pairs_ignore_identifier_names(tmp_path: Path) -> None:
    """Pair two bodies that differ only in the names of their values with score 1.0.

    The names differ in most three-token shingles, so a scan of the raw tokens misses
    this pair. The body keys differ, so the pair is not an exact duplicate either.
    """

    source = _write(
        tmp_path / "pkg" / "sizes.py",
        "def sizes_by_owner(records):\n"
        + textwrap.indent(_owner_totals_body("records", "record", "totals", "owner"), "    ")
        + "\n\ndef bytes_by_user(rows):\n"
        + textwrap.indent(_owner_totals_body("rows", "row", "counts", "user"), "    "),
    )

    report = analyze_python_files(tmp_path, [source], cross_name=CrossNameThresholds())

    assert report.duplicate_groups == ()
    assert [
        (pair.left.name, pair.right.name, pair.score) for pair in report.cross_name_pairs
    ] == [("sizes_by_owner", "bytes_by_user", 1.0)]


def test_cross_name_pairs_keep_a_pair_whose_statement_moved(tmp_path: Path) -> None:
    """Keep a pair that only the body tokens match, when a statement moved.

    The moved statement changes the order of first use, so every number in the renamed
    tokens shifts. The renamed comparison then fails, and the body tokens still pass.
    """

    core = (
        "margin = frame.width // 10\n"
        "inner = frame.width - 2 * margin\n"
        "columns = [inner // count for count in counts if count]\n"
        "offsets = [margin + column for column in columns]\n"
    )
    scale = "scale = settings.scale or 1.0\n"
    tail = (
        'return {"columns": columns, "offsets": offsets, "margin": margin, "scale": scale}\n'
    )
    source = _write(
        tmp_path / "pkg" / "layout.py",
        "def layout_columns(frame, settings, counts):\n"
        + textwrap.indent(scale + core + tail, "    ")
        + "\n\ndef plan_offsets(frame, settings, counts):\n"
        + textwrap.indent(core + scale + tail, "    "),
    )

    report = analyze_python_files(tmp_path, [source], cross_name=CrossNameThresholds())

    assert [(pair.left.name, pair.right.name) for pair in report.cross_name_pairs] == [
        ("layout_columns", "plan_offsets")
    ]
    assert 0.72 <= report.cross_name_pairs[0].score < 1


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
        "tracked_python_paths",
        lambda _root, *, include_tests: [valid, invalid],
    )

    assert command.main(["--root", str(tmp_path)]) == 1
    output = capsys.readouterr().out
    assert "production_functions=1" in output
    assert "parse_failures=1" in output
    assert "invalid.py" in output
