"""Check the Python-only rewrites: imports, the names they bind, and ``__file__`` paths."""

from __future__ import annotations

from dev.tools.move_paths.plan import MovePlan, parse_moves
from dev.tools.move_paths.references import rewrite_text

REPORT_MAP = "pkg/sorting/sorted_report.py pkg/sorting/report/build.py"


def _plan(map_text: str, tracked: list[str], texts: dict[str, str] | None = None) -> MovePlan:
    """Build a plan from map lines over ``tracked`` files."""
    return MovePlan.build(parse_moves([], map_text), tracked, texts or {})


def _rewrite(text: str, path: str, plan: MovePlan) -> tuple[str, list[str], list[str]]:
    """Return the rewritten text, the problems, and the notes."""
    return rewrite_text(text, path, plan)


def test_import_binds_the_new_module_name_and_renames_its_uses() -> None:
    """An import that bound the old module name binds the new one, and attributes stay."""
    plan = _plan(REPORT_MAP, ["pkg/sorting/sorted_report.py"])
    text = (
        "from pkg.sorting import sorted_report\n"
        "VALUE = sorted_report.VALUE + self.sorted_report\n"
        'LABEL = f"{sorted_report.NAME}"\n'
    )

    assert _rewrite(text, "pkg/use.py", plan) == (
        "from pkg.sorting.report import build\n"
        "VALUE = build.VALUE + self.sorted_report\n"
        'LABEL = f"{build.NAME}"\n',
        [],
        [],
    )


def test_bound_name_in_use_gets_the_package_prefix() -> None:
    """A new name that the file already uses gets the new package name as a prefix."""
    plan = _plan(REPORT_MAP, ["pkg/sorting/sorted_report.py"])
    text = "from pkg.sorting import sorted_report\nbuild = sorted_report.build\n"

    assert _rewrite(text, "pkg/use.py", plan)[0] == (
        "from pkg.sorting.report import build as report_build\nbuild = report_build.build\n"
    )


def test_import_keeps_the_old_name_when_code_reads_it_another_way() -> None:
    """A keyword with the old name, or a read in another file, keeps the import's old name."""
    texts = {"pkg/b.py": "x = use.sorted_report\n"}
    plan = _plan(REPORT_MAP, ["pkg/sorting/sorted_report.py", "pkg/b.py"], texts)
    kwarg_plan = _plan(REPORT_MAP, ["pkg/sorting/sorted_report.py"])
    text = "from pkg.sorting import sorted_report\nrun(sorted_report)\n"
    kwarg = "from pkg.sorting import sorted_report\nrun(sorted_report=sorted_report)\n"

    assert _rewrite(text, "pkg/use.py", plan) == (
        "from pkg.sorting.report import build as sorted_report\nrun(sorted_report)\n",
        [],
        ["keeps the import name sorted_report: pkg/b.py reads .sorted_report"],
    )
    assert _rewrite(kwarg, "pkg/use.py", kwarg_plan)[0] == (
        "from pkg.sorting.report import build as sorted_report\n"
        "run(sorted_report=sorted_report)\n"
    )


def test_import_with_a_comment_changes_in_place() -> None:
    """A ``noqa`` comment and a parenthesized layout stay when all names go to one package."""
    plan = _plan("GIS/ gis/", ["GIS/ugcs/route.py", "GIS/ugcs/waypoints.py"])
    text = (
        "import sys  # noqa: E402\n"
        "from GIS.ugcs import route  # noqa: E402\n"
        "from GIS.ugcs import (\n"
        "    waypoints,  # the planner\n"
        "    route as r,\n"
        ")\n"
    )

    assert _rewrite(text, "tools/plan.py", plan)[0] == text.replace("GIS.", "gis.")


def test_mixed_import_splits_into_one_statement_per_package() -> None:
    """Names that stay keep one import, and a trailing comment goes to each new import."""
    plan = _plan(REPORT_MAP, ["pkg/sorting/sorted_report.py", "pkg/sorting/other.py"])
    text = "if True:\n    from pkg.sorting import other as o, sorted_report  # noqa: E402\n"

    assert _rewrite(text, "pkg/use.py", plan)[0] == (
        "if True:\n"
        "    from pkg.sorting import other as o  # noqa: E402\n"
        "    from pkg.sorting.report import build  # noqa: E402\n"
    )


def test_import_that_needs_a_person_is_a_problem() -> None:
    """Code on the same line, or a comment inside a split import, needs a person first."""
    plan = _plan(REPORT_MAP, ["pkg/sorting/sorted_report.py"])
    shared = "import os; from pkg.sorting import sorted_report, other\n"
    commented = "from pkg.sorting import (\n    other,  # keep\n    sorted_report,\n)\n"

    assert _rewrite(shared, "pkg/use.py", plan)[1] == [
        "line 1: split this line before the move"
    ]
    assert _rewrite(commented, "pkg/use.py", plan)[1] == [
        "line 1: move the comments out of this import before the move"
    ]


def test_sibling_read_follows_a_moved_sibling() -> None:
    """``with_name`` names a sibling that moved below it through ``parent``, in parentheses."""
    plan = _plan("odm/guard.py odm/direct/guard.py", ["odm/guard.py", "odm/run.py"])
    text = 'SOURCE = Path(__file__).with_name("guard.py").read_text()\nRUN = "run.py"\n'
    moved_with_it = _plan("odm/guard.py odm/direct/guard.py\nodm/run.py odm/direct/run.py", [])

    assert _rewrite(text, "odm/run.py", plan)[0] == (
        'SOURCE = (Path(__file__).parent / "direct/guard.py").read_text()\nRUN = "run.py"\n'
    )
    assert _rewrite(text, "odm/run.py", moved_with_it)[0] == text


def test_moved_file_keeps_its_folder_reads() -> None:
    """A moved file still reads a folder that stayed and a sibling that moved with it."""
    plan = _plan(
        "chirp/sync.py chirp/milesight/sync.py\n"
        "chirp/codecs/em500.js chirp/milesight/codecs/em500.js",
        ["chirp/sync.py", "chirp/codecs/em500.js", "chirp/codecs/other.js"],
    )
    text = (
        'CODEC = Path(__file__).parent / "codecs" / "em500.js"\n'
        'OTHER = Path(__file__).parent / "codecs" / "other.js"\n'
        "ROOT = Path(__file__).resolve().parents[1]\n"
    )

    assert _rewrite(text, "chirp/sync.py", plan) == (
        'CODEC = Path(__file__).parent / "codecs" / "em500.js"\n'
        'OTHER = Path(__file__).parent.parent / "codecs" / "other.js"\n'
        "ROOT = Path(__file__).resolve().parents[2]\n",
        [],
        [],
    )


def test_moved_file_keeps_parents_on_the_same_folder() -> None:
    """A ``parents[N]`` index follows the depth when its folder is above both locations."""
    plan = _plan("a/b/x.py a/b/c/x.py\na/b/y.py d/y.py", ["a/b/x.py", "a/b/y.py"])
    text = "ROOT = Path(__file__).resolve().parents[2]\nHERE = Path(__file__).parents[0]\n"

    assert _rewrite(text, "a/b/x.py", plan) == (
        "ROOT = Path(__file__).resolve().parents[3]\nHERE = Path(__file__).parents[1]\n",
        [],
        [],
    )
    assert _rewrite(text, "a/b/y.py", plan) == (
        "ROOT = Path(__file__).resolve().parents[1]\nHERE = Path(__file__).parents[0]\n",
        [],
        ["uses __file__; check paths that depend on folder depth"],
    )


def test_import_keeps_explicit_re_exports_and_names_that_stay() -> None:
    """``name as name`` stays a re-export, and an import that does not move is unchanged."""
    plan = _plan(
        "GIS/ gis/\n" + REPORT_MAP, ["GIS/ugcs/route.py", "pkg/sorting/sorted_report.py"]
    )
    text = (
        "from tests.support.db import postgres_socket as postgres_socket\n"
        "from GIS.ugcs import route as route\n"
        "from pkg.sorting import sorted_report as sorted_report\n"
    )

    assert _rewrite(text, "tests/test_x.py", plan)[0] == (
        "from tests.support.db import postgres_socket as postgres_socket\n"
        "from gis.ugcs import route as route\n"
        "from pkg.sorting.report import build as sorted_report\n"
    )


def test_module_import_under_its_own_name_becomes_a_from_import() -> None:
    """``import a.old as old`` binds the module name, so it follows the new name."""
    plan = _plan(REPORT_MAP, ["pkg/sorting/sorted_report.py"])
    text = (
        "import pkg.sorting.sorted_report as sorted_report\n"
        "import pkg.sorting.sorted_report as report\n"
        "VALUE = sorted_report.VALUE\n"
    )

    assert _rewrite(text, "pkg/use.py", plan)[0] == (
        "from pkg.sorting.report import build\n"
        "import pkg.sorting.report.build as report\n"
        "VALUE = build.VALUE\n"
    )


def test_wrapped_sibling_read_keeps_its_precedence() -> None:
    """A formatter-wrapped ``with_name`` chain gets parentheses before ``.read_text``."""
    plan = _plan("odm/guard.py odm/direct/guard.py", ["odm/guard.py"])
    text = (
        "source = (\n"
        "    Path(__file__)\n"
        '    .with_name("guard.py")\n'
        '    .read_text(encoding="utf-8")\n'
        ")\n"
    )

    assert _rewrite(text, "odm/run.py", plan)[0] == (
        "source = (\n"
        '    (Path(__file__).parent / "direct/guard.py")\n'
        '    .read_text(encoding="utf-8")\n'
        ")\n"
    )
