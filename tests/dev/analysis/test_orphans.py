"""Check which symbols the orphan report marks as unreachable or reached only by tests."""

from dataclasses import replace
from pathlib import Path

import pytest

from dev.analysis.code_index import build_index
from dev.analysis.settings import load_config
from dev.analysis.orphans import find_orphans
from tests.support.git_repository_support import GitRepository


def _orphans(root: Path) -> dict[str, dict[str, object]]:
    """Index the example repository and return its orphans by symbol ID."""

    config = load_config()
    index = build_index(root, config)
    return {
        row["symbol_id"]: row for row in find_orphans(index.symbols, index.references, config)
    }


def test_dead_code_is_unreachable_even_when_dead_code_calls_it(analysis_repo: Path) -> None:
    """Report a function that only an unreachable function calls, and name that caller."""

    orphans = _orphans(analysis_repo)

    assert orphans["pkg.impl:dead_root"]["category"] == "unreachable"
    assert orphans["pkg.impl:dead_leaf"]["category"] == "unreachable"
    assert orphans["pkg.impl:dead_leaf"]["dead_callers"] == ["pkg.impl:dead_root"]
    assert orphans["pkg.base:Child.unused"]["category"] == "unreachable"
    assert orphans["pkg.job:unused_job"]["category"] == "unreachable"


def test_dead_callers_are_resolved_references_from_unreachable_code(
    analysis_repo: Path,
) -> None:
    """Leave out a call through ``obj.name``, and a function that only calls itself."""

    orphans = _orphans(analysis_repo)

    assert orphans["pkg.job:unused_job"]["dead_callers"] == []
    assert orphans["pkg.job:unused_job"]["reason"] == "no resolved reference names it"
    assert orphans["pkg.helpers:countdown"]["category"] == "unreachable"
    assert orphans["pkg.helpers:countdown"]["dead_callers"] == []


def test_production_code_that_only_tests_reach_is_test_only(analysis_repo: Path) -> None:
    """Separate code that only the test suite runs from code that nothing runs."""

    assert _orphans(analysis_repo)["pkg.impl:only_tested"]["category"] == "test-only"


def test_confidence_is_high_only_when_no_other_file_names_the_symbol(
    analysis_repo: Path,
) -> None:
    """Lower the confidence when another file, such as a README, names the symbol."""

    orphans = _orphans(analysis_repo)

    assert orphans["pkg.impl:dead_root"]["confidence"] == "high"
    assert orphans["pkg.impl:dead_leaf"]["confidence"] == "medium"


def test_an_unreachable_module_is_reported_once_for_all_its_members(
    analysis_repo: Path,
) -> None:
    """Report the module and count its members, instead of one row for each member."""

    orphans = _orphans(analysis_repo)

    assert orphans["pkg.unused_module"]["members"] == 1
    assert "pkg.unused_module:lonely" not in orphans


def test_entrypoints_and_the_code_they_reach_are_never_orphans(analysis_repo: Path) -> None:
    """Keep each entry kind live: main guard, script, text reference, and registration."""

    orphans = _orphans(analysis_repo)

    live = {
        "pkg",
        "pkg.cli",
        "pkg.cli:main",
        "pkg.impl:exported",
        "pkg.impl:helper",
        "pkg.base:Base.run",
        "pkg.base:Base.step",
        "pkg.base:Child.step",
        "pkg.base:Child.__repr__",
        "pkg.worker",
        "pkg.worker:work",
        "pkg.job:handler",
        "pkg.api",
        "pkg.api:health",
        "pkg.defs:build",
        "tests.test_impl",
        "tests.test_impl:test_only",
    }
    assert live.isdisjoint(orphans)


def test_fallback_and_sibling_imports_both_reach_their_targets(analysis_repo: Path) -> None:
    """Follow each import of a name, also the sibling import of a script in its folder."""

    orphans = _orphans(analysis_repo)

    assert "pkg.helpers:assist" not in orphans
    assert "pkg.helpers:sibling_only" not in orphans


def test_framework_hooks_and_unittest_cases_are_entrypoints(analysis_repo: Path) -> None:
    """Keep a pytest hook of a plugin with its plugin, and collect ``TestCase`` classes."""

    orphans = _orphans(analysis_repo)

    assert orphans["pkg.plugin"]["category"] == "test-only"
    assert "pkg.plugin:pytest_configure" not in orphans
    assert "tests.test_cases:Checks" not in orphans
    assert "tests.test_hooks:setup_module" not in orphans
    assert "tests.test_hooks:TestBox.setup_method" not in orphans
    assert "tests.shared_cases:SharedChecks.test_shared" not in orphans


def test_only_a_base_that_is_not_inert_keeps_the_methods_of_a_subclass(
    analysis_repo: Path,
) -> None:
    """Keep ``visit_Name`` of a ``NodeVisitor``, and report a method of an ``Enum``."""

    orphans = _orphans(analysis_repo)

    assert "pkg.visitors:Finder.visit_Name" not in orphans
    assert orphans["pkg.visitors:Color.describe"]["category"] == "unreachable"


def test_each_definition_of_a_name_lives_with_the_others(analysis_repo: Path) -> None:
    """Keep a conditional second definition live when code calls the name."""

    config = load_config()
    index = build_index(analysis_repo, config)
    variant = next(row for row in index.symbols if row["symbol_id"] == "pkg.loader:load@7")
    orphans = {
        row["symbol_id"] for row in find_orphans(index.symbols, index.references, config)
    }

    assert variant["variant_of"] == "pkg.loader:load"
    assert {"pkg.loader:load", "pkg.loader:load@7"}.isdisjoint(orphans)
    assert "pkg.loader:Reader@15.read" in {row["symbol_id"] for row in index.symbols}
    assert "pkg.loader:Reader@15.read" not in orphans


def test_a_configured_entrypoint_must_name_a_symbol(analysis_repo: Path) -> None:
    """Stop with an error that names the entry, so a typo cannot hide an orphan."""

    config = replace(load_config(), entry_modules=("pkg.missing",))
    index = build_index(analysis_repo, config)

    with pytest.raises(ValueError, match="pkg.missing"):
        find_orphans(index.symbols, index.references, config)


def test_a_module_that_works_inside_a_try_block_is_a_script(analysis_repo: Path) -> None:
    """Treat module-level work inside a block as a script, which runs by itself."""

    assert "pkg.probe-script" not in _orphans(analysis_repo)


def test_notebook_code_cells_run_as_a_module(analysis_repo: Path) -> None:
    """Index a notebook's code cells, so a call through a module alias reaches its target."""

    config = replace(load_config(), dependents=(), languages=("python",))
    index = build_index(analysis_repo, config)
    symbols = {row["symbol_id"]: row for row in index.symbols}
    orphans = {
        row["symbol_id"] for row in find_orphans(index.symbols, index.references, config)
    }

    assert index.failures == []
    assert symbols["notebooks.demo"]["file"] == "notebooks/demo.ipynb"
    assert "pkg.notebook_helpers:load_frame" not in orphans
    assert "pkg.notebook_helpers:timed" not in orphans


def test_production_reach_stops_at_test_files(analysis_repo: Path) -> None:
    """Count code that a test runner reaches as test-only, also when CI names the runner."""

    orphans = _orphans(analysis_repo)

    assert orphans["pkg.checks"]["category"] == "test-only"
    assert orphans["pkg.checks"]["members"] == 1
    assert "tests.case_runner" not in orphans
    assert "tests.conftest" not in orphans


def test_a_bare_file_name_names_the_file_beside_the_text(analysis_repo: Path) -> None:
    """Resolve ``runner.py`` in a script to its sibling, not to every file of that name."""

    orphans = _orphans(analysis_repo)

    assert "pkg.tools.runner" not in orphans
    assert orphans["pkg.jobs.runner"]["category"] == "unreachable"


def test_a_registration_decorator_counts_through_its_import(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Keep a fixture that ``from pytest import fixture`` registers, as ``@pytest.fixture``."""

    root = git_repository(
        tmp_path,
        {
            "tests/conftest.py": (
                "from pytest import fixture\n\n\n@fixture\ndef box():\n    return 1\n"
            ),
        },
    )

    assert "tests.conftest:box" not in _orphans(root)


def test_an_annotated_parameter_reaches_only_the_methods_of_its_type(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Keep a method that a typed parameter calls, and report a method with only its name.

    A parameter of type ``Any`` or of a ``Protocol`` still reaches each method of its name,
    and a typed parameter reaches the methods of a test fake without the base.
    """

    files = {
        "pkg/__init__.py": "",
        "pkg/shapes.py": (
            "from typing import Protocol\n"
            "\n"
            "\n"
            "class Box:\n"
            "    def size(self) -> int:\n"
            "        return 1\n"
            "\n"
            "\n"
            "class Crate:\n"
            "    def size(self) -> int:\n"
            "        return 2\n"
            "\n"
            "    def width(self) -> int:\n"
            "        return 3\n"
            "\n"
            "\n"
            "class Lid:\n"
            "    def length(self) -> int:\n"
            "        return 4\n"
            "\n"
            "\n"
            "class Long(Protocol):\n"
            "    def length(self) -> int: ...\n"
        ),
        "pkg/run.py": (
            "from typing import Any\n"
            "\n"
            "from pkg.shapes import Box, Crate, Lid, Long\n"
            "\n"
            "\n"
            "def measure(box: Box) -> int:\n"
            "    return box.size()\n"
            "\n"
            "\n"
            "def loose(item: Any) -> int:\n"
            "    return item.width()\n"
            "\n"
            "\n"
            "def count(item: Long) -> int:\n"
            "    return item.length()\n"
            "\n"
            "\n"
            'if __name__ == "__main__":\n'
            "    print(measure(Box()), loose(Crate()), count(Lid()))\n"
        ),
        "tests/test_run.py": (
            "from pkg.run import measure\n"
            "\n"
            "\n"
            "class FakeBox:\n"
            "    def size(self) -> int:\n"
            "        return 5\n"
            "\n"
            "\n"
            "def test_measure() -> None:\n"
            "    assert measure(FakeBox()) == 5\n"
        ),
    }
    config = replace(load_config(), dependents=(), languages=("python",))
    index = build_index(git_repository(tmp_path, files), config)

    found = find_orphans(index.symbols, index.references, config)

    assert [row["symbol_id"] for row in found] == ["pkg.shapes:Crate.size"]
