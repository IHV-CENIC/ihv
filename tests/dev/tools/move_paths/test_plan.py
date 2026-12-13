"""Check how the move plan reads moves and names each moved path, module, and folder."""

from __future__ import annotations

import pytest

from dev.tools.move_paths.plan import Move, MovePlan, parse_moves


def _plan(map_text: str, tracked: list[str], texts: dict[str, str] | None = None) -> MovePlan:
    """Build a plan from map lines over ``tracked`` files."""
    return MovePlan.build(parse_moves([], map_text), tracked, texts or {})


def test_parse_moves_reads_pairs_map_lines_and_folders() -> None:
    """Arguments and map lines give the same moves, and a final ``/`` marks a folder."""
    moves = parse_moves(["a/b.py=a/c/b.py"], "# comment\n\nx/ y/  # note\nk/x.js k/m/x.js\n")

    assert moves == [Move("a/b.py", "a/c/b.py"), Move("x/", "y/"), Move("k/x.js", "k/m/x.js")]
    assert [move.is_folder for move in moves] == [False, True, False]


@pytest.mark.parametrize(
    ("pairs", "map_text"),
    [
        (["a/b.py"], ""),
        (["/a/b.py=a/c.py"], ""),
        (["a/b.py=../c.py"], ""),
        ([], "a/b.py a/c.txt"),
        ([], "a/ a/b.py"),
        (["a.py=b.py", "a.py=c.py"], ""),
        ([], "a/ a/b/"),
        ([], "a/ b/\na/x.py c/x.py"),
        ([], "a/ b/\nc/x.py b/x.py"),
    ],
    ids=[
        "missing-target",
        "absolute",
        "outside",
        "python-to-text",
        "folder-to-file",
        "repeated",
        "into-itself",
        "inside-old-folder",
        "inside-new-folder",
    ],
)
def test_parse_moves_refuses_bad_input(pairs: list[str], map_text: str) -> None:
    """Each malformed move stops the run before any file is read."""
    with pytest.raises(ValueError):
        parse_moves(pairs, map_text)


def test_folder_move_expands_to_files_folders_and_modules() -> None:
    """A folder move moves each tracked file, each folder below it, and each module name."""
    plan = _plan("GIS/ gis/", ["GIS/ugcs/route.py", "GIS/README.md", "tests/GIS/test_a.py"])

    assert plan.files == {
        "GIS/ugcs/route.py": "gis/ugcs/route.py",
        "GIS/README.md": "gis/README.md",
    }
    assert plan.directories == {"GIS": "gis", "GIS/ugcs": "gis/ugcs"}
    assert plan.new_path("GIS/ugcs/untracked.json") == "gis/ugcs/untracked.json"
    assert plan.new_path("tests/GIS/test_a.py") == "tests/GIS/test_a.py"
    assert plan.new_module("GIS.ugcs.route.main") == "gis.ugcs.route.main"
    assert plan.new_module("tests.GIS") == "tests.GIS"


def test_folder_moves_only_when_all_its_tracked_files_move_together() -> None:
    """A folder that keeps one file, or whose files go to two places, does not move."""
    tracked = ["a/x.py", "a/y.py", "b/x.py", "b/y.py", "c/x.py", "c/y.py", "e/x.py"]
    moves = "a/x.py n/a/x.py\nb/x.py m/b/x.py\nb/y.py k/b/y.py\nc/ d/\ne/x.py e/sub/x.py"
    plan = _plan(moves, tracked)

    assert plan.directories == {"c": "d"}


def test_folder_move_needs_a_tracked_file() -> None:
    """A folder move with nothing tracked below it names a missing source."""
    with pytest.raises(FileNotFoundError):
        _plan("empty/ full/", ["other/x.py"])


def test_quoted_names_are_names_of_one_tracked_file() -> None:
    """A bare file or module name counts only when it names one tracked file."""
    tracked = ["pkg/sorted_report.py", "pkg/sorted_summary.py", "other/sorted_summary.py"]
    plan = _plan(
        "pkg/sorted_report.py pkg/report/build.py\n"
        "pkg/sorted_summary.py pkg/report/summary.py",
        tracked,
        {"pkg/sorted_report.py": "", "other/sorted_summary.py": ""},
    )

    assert plan.quoted_files == {"sorted_report.py": "pkg/report/build.py"}
    assert plan.quoted_modules == {"sorted_report": "pkg.report.build"}


def test_quoted_module_name_skips_a_name_that_code_defines() -> None:
    """A module name that is also a function name is not rewritten in documents."""
    texts = {"pkg/use.py": "def sorted_report():\n    pass\n"}
    plan = _plan("pkg/sorted_report.py pkg/report/build.py", ["pkg/sorted_report.py"], texts)

    assert plan.quoted_files == {"sorted_report.py": "pkg/report/build.py"}
    assert plan.quoted_modules == {}


def test_import_keeps_a_name_that_code_reads_as_an_attribute_or_string() -> None:
    """``module.old_name`` or ``"old_name"`` can read an import's bound name, so it stays."""
    texts = {
        "pkg/a.py": "TARGET = 'pkg.sorting.sorted_report.VALUE'\n",
        "pkg/b.py": "x = use.sorted_report\n",
        "pkg/c.py": "monkeypatch.setattr(use, 'sorted_summary', fake)\n",
    }
    plan = _plan(
        "pkg/sorting/sorted_report.py pkg/sorting/report/build.py\n"
        "pkg/sorting/sorted_summary.py pkg/sorting/report/summary.py\n"
        "pkg/sorting/sorted_other.py pkg/sorting/report/other.py",
        list(texts),
        texts,
    )

    assert plan.kept_aliases == {
        "sorted_report": "pkg/b.py reads .sorted_report",
        "sorted_summary": "pkg/c.py names 'sorted_summary'",
    }
