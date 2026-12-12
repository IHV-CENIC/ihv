"""Check that the module mover moves files and rewrites every tracked reference."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from dev.tools.move_python_modules import (
    Move,
    MoveBlocked,
    move_modules,
    parse_moves,
    rewrite_text,
)

REPORT = Move("pkg/sorting/sorted_report.py", "pkg/sorting/report/build.py")
AUDIT = "tests/fixtures/operational_evidence/audit.json"


def _repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, files: dict[str, str]) -> Path:
    """Create a Git repository under ``tmp_path`` that tracks ``files``."""
    for name in ("GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(name, raising=False)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    return tmp_path


def test_move_rewrites_imports_patches_commands_lists_and_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each reference form gets the new name, and records of the past keep the old one."""
    root = _repo(
        tmp_path,
        monkeypatch,
        {
            "pkg/sorting/sorted_report.py": "VALUE = 1\n",
            "pkg/sorting/sorted_report_options.py": "OPTION = 2\n",
            "pkg/use.py": (
                "from pkg.sorting import sorted_report as _report\n"
                "from pkg.sorting import sorted_report\n"
                "import pkg.sorting.sorted_report_options as options\n"
                "TARGET = 'pkg.sorting.sorted_report.VALUE'\n"
            ),
            "run.sh": "python -m pkg.sorting.sorted_report --check\n",
            "image-sources.list": "pkg/sorting/sorted_report.py\n",
            "pkg/README.md": "[report](sorting/sorted_report.py#L1)\n",
            "CHANGELOG.md": "pkg/sorting/sorted_report.py was added.\n",
            "tmp/notes.md": "pkg.sorting.sorted_report\n",
            AUDIT: '["pkg/sorting/sorted_report.py"]\n',
        },
    )

    rewritten, notes = move_modules(root, [REPORT])

    assert rewritten == ["image-sources.list", "pkg/README.md", "pkg/use.py", "run.sh"]
    assert notes == []
    assert not (root / REPORT.old).exists()
    assert (root / REPORT.new).read_text(encoding="utf-8") == "VALUE = 1\n"
    assert (root / "pkg/use.py").read_text(encoding="utf-8") == (
        "from pkg.sorting.report import build as _report\n"
        "from pkg.sorting.report import build as sorted_report\n"
        "import pkg.sorting.sorted_report_options as options\n"
        "TARGET = 'pkg.sorting.report.build.VALUE'\n"
    )
    assert (root / "run.sh").read_text(encoding="utf-8") == (
        "python -m pkg.sorting.report.build --check\n"
    )
    assert (root / "image-sources.list").read_text(encoding="utf-8") == (
        "pkg/sorting/report/build.py\n"
    )
    assert (root / "pkg/README.md").read_text(encoding="utf-8") == (
        "[report](sorting/report/build.py#L1)\n"
    )
    assert "sorted_report.py" in (root / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "sorted_report" in (root / "tmp/notes.md").read_text(encoding="utf-8")
    assert (root / AUDIT).read_text(encoding="utf-8") == '["pkg/sorting/sorted_report.py"]\n'


def test_mixed_import_splits_into_one_statement_per_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Names that stay keep one import, and each moved module keeps its bound name."""
    use = (
        "if True:\n"
        "    from pkg.sorting import (\n"
        "        other as o,\n"
        "        sorted_report,\n"
        "    )\n"
    )
    root = _repo(
        tmp_path,
        monkeypatch,
        {"pkg/sorting/sorted_report.py": "", "pkg/sorting/other.py": "", "pkg/use.py": use},
    )

    move_modules(root, [REPORT])

    assert (root / "pkg/use.py").read_text(encoding="utf-8") == (
        "if True:\n"
        "    from pkg.sorting import other as o\n"
        "    from pkg.sorting.report import build as sorted_report\n"
    )


def test_import_that_shares_a_line_blocks_the_move_and_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A line with other code needs a person to split it, so nothing moves."""
    use = "import os; from pkg.sorting import sorted_report\n"
    root = _repo(
        tmp_path, monkeypatch, {"pkg/sorting/sorted_report.py": "", "pkg/use.py": use}
    )

    with pytest.raises(MoveBlocked) as blocked:
        move_modules(root, [REPORT])

    assert blocked.value.problems == ["pkg/use.py: line 1: split this line before the move"]
    assert (root / REPORT.old).exists()
    assert (root / "pkg/use.py").read_text(encoding="utf-8") == use


def test_existing_target_stops_before_any_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A move never overwrites a file, and it stops before any rewrite."""
    root = _repo(
        tmp_path,
        monkeypatch,
        {REPORT.old: "", REPORT.new: "", "use.py": "import pkg.sorting.sorted_report\n"},
    )

    with pytest.raises(FileExistsError):
        move_modules(root, [REPORT])

    assert (root / "use.py").read_text(
        encoding="utf-8"
    ) == "import pkg.sorting.sorted_report\n"


def test_moved_file_that_reads_its_own_path_gets_a_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ``__file__`` path can depend on folder depth, so the move reports it."""
    root = _repo(tmp_path, monkeypatch, {REPORT.old: "ROOT = __file__\n"})

    assert move_modules(root, [REPORT]) == (
        [],
        [f"{REPORT.new}: uses __file__; check paths that depend on folder depth"],
    )


def test_dry_run_lists_rewrites_and_moves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dry run lists the files to rewrite and leaves the disk unchanged."""
    root = _repo(
        tmp_path, monkeypatch, {REPORT.old: "", "use.py": "import pkg.sorting.sorted_report\n"}
    )

    assert move_modules(root, [REPORT], dry_run=True) == (["use.py"], [])
    assert (root / REPORT.old).exists()


def test_rewrite_leaves_longer_module_names_alone() -> None:
    """A module whose name starts with the moved name keeps its references."""
    text = "pkg.sorting.sorted_report_options and pkg/sorting/sorted_report_options.py\n"

    assert rewrite_text(text, "notes.txt", [REPORT]) == (text, [])


def test_parse_moves_reads_pairs_and_map_lines() -> None:
    """Arguments and map lines give the same moves, and comments are ignored."""
    moves = parse_moves(["a/b.py=a/c/b.py"], "# comment\n\nx/y.py x/z/y.py  # note\n")

    assert moves == [Move("a/b.py", "a/c/b.py"), Move("x/y.py", "x/z/y.py")]


@pytest.mark.parametrize(
    ("pairs", "map_text"),
    [
        (["a/b.py"], ""),
        (["/a/b.py=a/c.py"], ""),
        ([], "a/b.py a/c.txt"),
        (["a.py=b.py", "a.py=c.py"], ""),
    ],
    ids=["missing-target", "absolute", "not-python", "repeated"],
)
def test_parse_moves_refuses_bad_input(pairs: list[str], map_text: str) -> None:
    """Each malformed move stops the run before any file is read."""
    with pytest.raises(ValueError):
        parse_moves(pairs, map_text)


def test_moved_file_keeps_parents_on_the_same_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ``parents[N]`` index follows the depth when its folder is above both locations."""
    deeper = Move("a/b/x.py", "a/b/c/x.py")
    across = Move("a/b/y.py", "d/y.py")
    text = "ROOT = Path(__file__).resolve().parents[2]\nHERE = Path(__file__).parents[0]\n"
    root = _repo(tmp_path, monkeypatch, {deeper.old: text, across.old: text})

    _, notes = move_modules(root, [deeper, across])

    assert (root / deeper.new).read_text(encoding="utf-8") == (
        "ROOT = Path(__file__).resolve().parents[3]\nHERE = Path(__file__).parents[1]\n"
    )
    assert (root / across.new).read_text(encoding="utf-8") == (
        "ROOT = Path(__file__).resolve().parents[1]\nHERE = Path(__file__).parents[0]\n"
    )
    assert notes == [f"{across.new}: uses __file__; check paths that depend on folder depth"]


def test_old_names_left_in_strings_comments_and_docs_get_a_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bare old name survives the rewrite, so the move reports each line that holds one."""
    test_text = (
        "SOURCE = 'x'\n"
        "assert 'sorted_report import' not in SOURCE\n"
        "# sorted_report helpers\n"
        "sorted_report = 1\n"
    )
    root = _repo(
        tmp_path,
        monkeypatch,
        {REPORT.old: "", "tests/test_use.py": test_text, "docs.md": "Read `sorted_report`.\n"},
    )

    _, notes = move_modules(root, [REPORT])

    assert notes == [
        "docs.md:1: sorted_report",
        "tests/test_use.py:2: sorted_report",
        "tests/test_use.py:3: sorted_report",
    ]
