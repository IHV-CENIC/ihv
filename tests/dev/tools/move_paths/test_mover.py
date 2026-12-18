"""Check that the mover moves files and folders and rewrites every tracked reference."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from dev.tools.move_paths.mover import MoveBlocked, main, move_paths
from dev.tools.move_paths.plan import Move
from tests.support.git_repository_support import GitRepository

REPORT = Move("pkg/sorting/sorted_report.py", "pkg/sorting/report/build.py")
AUDIT = "tests/fixtures/operational_evidence/audit.json"
QUALIFICATION = "tests/fixtures/weather-gov-image-entrypoints.json"
EXAMPLES = ("dev/tools/move_paths/example.py", "tests/dev/tools/move_paths/test_example.py")


def test_move_rewrites_imports_patches_commands_lists_and_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_repository: GitRepository
) -> None:
    """Each reference form gets the new name, and records of the past keep the old one."""
    root = git_repository(
        tmp_path,
        {
            REPORT.old: "VALUE = 1\n",
            "pkg/sorting/sorted_report_options.py": "OPTION = 2\n",
            "pkg/use.py": (
                "from pkg.sorting import sorted_report as _report\n"
                "from pkg.sorting import sorted_report\n"
                "import pkg.sorting.sorted_report_options as options\n"
                "TARGET = 'pkg.sorting.sorted_report.VALUE'\n"
                "VALUE = sorted_report.VALUE\n"
            ),
            "run.sh": "python -m pkg.sorting.sorted_report --check\n",
            "image-sources.list": "pkg/sorting/sorted_report.py\n",
            "pkg/README.md": "[report](sorting/sorted_report.py#L1)\n",
            "CHANGELOG.md": "pkg/sorting/sorted_report.py was added.\n",
            "tmp/notes.md": "pkg.sorting.sorted_report\n",
            AUDIT: '["pkg/sorting/sorted_report.py"]\n',
            QUALIFICATION: '{"entrypoint": "pkg.sorting.sorted_report"}\n',
            **{name: "MAP = 'pkg/sorting/sorted_report.py'\n" for name in EXAMPLES},
        },
    )

    rewritten, notes = move_paths(root, [REPORT])

    assert rewritten == ["image-sources.list", "pkg/README.md", "pkg/use.py", "run.sh"]
    assert notes == []
    assert not (root / REPORT.old).exists()
    assert (root / REPORT.new).read_text(encoding="utf-8") == "VALUE = 1\n"
    assert (root / "pkg/use.py").read_text(encoding="utf-8") == (
        "from pkg.sorting.report import build as _report\n"
        "from pkg.sorting.report import build\n"
        "import pkg.sorting.sorted_report_options as options\n"
        "TARGET = 'pkg.sorting.report.build.VALUE'\n"
        "VALUE = build.VALUE\n"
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
    assert (root / QUALIFICATION).read_text(encoding="utf-8") == (
        '{"entrypoint": "pkg.sorting.sorted_report"}\n'
    )
    for name in EXAMPLES:
        assert (root / name).read_text(
            encoding="utf-8"
        ) == "MAP = 'pkg/sorting/sorted_report.py'\n"


def test_folder_rename_changes_letter_case_and_keeps_untracked_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_repository: GitRepository
) -> None:
    """``GIS/`` becomes ``gis/`` on any file system, and its untracked files go with it."""
    root = git_repository(
        tmp_path,
        {
            "GIS/ugcs/route.py": "from GIS.ugcs import waypoints\n",
            "GIS/ugcs/waypoints.py": "",
            "Dockerfile.dagster": "COPY GIS/ugcs/ /workspace/GIS/ugcs/\n",
            "pyproject.toml": 'src = [\n  "GIS",\n]\n',
        },
    )
    (root / "GIS/ugcs/local.json").write_text("{}\n", encoding="utf-8")

    rewritten, notes = move_paths(root, [Move("GIS/", "gis/")])

    assert "gis" in os.listdir(root)
    assert "GIS" not in os.listdir(root)
    assert (root / "gis/ugcs/local.json").read_text(encoding="utf-8") == "{}\n"
    assert rewritten == ["Dockerfile.dagster", "gis/ugcs/route.py"]
    assert (root / "gis/ugcs/route.py").read_text(encoding="utf-8") == (
        "from gis.ugcs import waypoints\n"
    )
    assert (root / "Dockerfile.dagster").read_text(encoding="utf-8") == (
        "COPY gis/ugcs/ /workspace/gis/ugcs/\n"
    )
    assert notes == ["pyproject.toml:2: GIS"]


def test_import_that_needs_a_person_blocks_the_move_and_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_repository: GitRepository
) -> None:
    """An import to split on a line with other code needs a person, so nothing moves."""
    use = "import os; from pkg.sorting import other, sorted_report\n"
    root = git_repository(tmp_path, {REPORT.old: "", "pkg/use.py": use})

    with pytest.raises(MoveBlocked) as blocked:
        move_paths(root, [REPORT])

    assert blocked.value.problems == ["pkg/use.py: line 1: split this line before the move"]
    assert (root / REPORT.old).exists()
    assert (root / "pkg/use.py").read_text(encoding="utf-8") == use


def test_existing_target_stops_before_any_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_repository: GitRepository
) -> None:
    """A move never overwrites a file, and it stops before any rewrite."""
    use = "import pkg.sorting.sorted_report\n"
    root = git_repository(tmp_path, {REPORT.old: "", REPORT.new: "", "use.py": use})

    with pytest.raises(FileExistsError):
        move_paths(root, [REPORT])

    assert (root / "use.py").read_text(encoding="utf-8") == use


def test_missing_source_stops_before_any_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_repository: GitRepository
) -> None:
    """A folder move needs the folder, and a file move needs the file."""
    root = git_repository(tmp_path, {"use.py": ""})

    with pytest.raises(FileNotFoundError):
        move_paths(root, [Move("GIS/", "gis/")])
    with pytest.raises(FileNotFoundError):
        move_paths(root, [REPORT])


def test_moved_file_that_reads_its_own_path_gets_a_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_repository: GitRepository
) -> None:
    """A ``__file__`` path can depend on folder depth, so the move reports it."""
    root = git_repository(tmp_path, {REPORT.old: "ROOT = __file__\n"})

    assert move_paths(root, [REPORT]) == (
        [],
        [f"{REPORT.new}: uses __file__; check paths that depend on folder depth"],
    )


def test_dry_run_lists_rewrites_and_moves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_repository: GitRepository
) -> None:
    """A dry run lists the files to rewrite and leaves the disk unchanged."""
    use = "import pkg.sorting.sorted_report\n"
    root = git_repository(tmp_path, {REPORT.old: "", "use.py": use})

    assert move_paths(root, [REPORT], dry_run=True) == (["use.py"], [])
    assert (root / REPORT.old).exists()
    assert (root / "use.py").read_text(encoding="utf-8") == use


def test_old_names_left_in_strings_comments_and_docs_get_a_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_repository: GitRepository
) -> None:
    """A bare old name survives the rewrite, so the move reports each line that holds one."""
    test_text = (
        "SOURCE = 'x'\n"
        "assert 'sorted_report import' not in SOURCE\n"
        "# sorted_report helpers\n"
        "sorted_report = 1\n"
    )
    root = git_repository(
        tmp_path,
        {REPORT.old: "", "tests/test_use.py": test_text, "docs.md": "Read `sorted_report`.\n"},
    )

    _, notes = move_paths(root, [REPORT])

    assert notes == [
        "docs.md:1: sorted_report",
        "tests/test_use.py:2: sorted_report",
        "tests/test_use.py:3: sorted_report",
    ]


def test_main_prints_rewrites_and_checks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    git_repository: GitRepository,
) -> None:
    """The command prints each rewrite to stdout and each note to stderr."""
    root = git_repository(
        tmp_path,
        {REPORT.old: "", "use.py": "import pkg.sorting.sorted_report  # sorted_report\n"},
    )
    (root / "moves.txt").write_text(f"{REPORT.old} {REPORT.new}  # split\n", encoding="utf-8")
    monkeypatch.chdir(root)

    assert main(["--map", "moves.txt", "--dry-run"]) == 0

    output = capsys.readouterr()
    assert output.out == "rewrite use.py\n"
    assert output.err == "check use.py:1: sorted_report\n"
