"""Check the symbol records and resolved references that the code index writes."""

from dataclasses import replace
import json
from pathlib import Path
import subprocess

import pytest

from dev.analysis.code_index import CodeIndex, build_index, write_index
from dev.analysis.records import SCHEMA_VERSION, parse_command, read_index
from dev.analysis.orphans import find_orphans
from dev.analysis.settings import DEFAULT_CONFIG, load_config
from tests.support.git_repository_support import GitRepository


def _index(root: Path) -> CodeIndex:
    """Index the example repository with the repository's own settings."""

    return build_index(root, load_config())


def _edges(index: CodeIndex) -> set[tuple[str, str, str]]:
    """Return each reference as a caller, callee, and kind."""

    return {(ref["caller"], ref["callee"], ref["kind"]) for ref in index.references}


def test_symbol_records_name_their_kind_place_signature_and_docstring(
    analysis_repo: Path,
) -> None:
    """Give each module, class, function, and method one record with its source span."""

    symbols = {row["symbol_id"]: row for row in _index(analysis_repo).symbols}

    exported = symbols["pkg.impl:exported"]
    assert exported["language"] == "python"
    assert exported["kind"] == "function"
    assert exported["file"] == "pkg/impl.py"
    assert (exported["start_line"], exported["end_line"]) == (4, 9)
    assert exported["signature"] == "def exported(x: int) -> int"
    assert exported["docstring"] == "Return x.\n\nMore text."
    assert symbols["pkg.impl"]["kind"] == "module"
    assert symbols["pkg.impl"]["docstring"] == "Implement the exported helper."
    assert symbols["pkg.base:Child"]["kind"] == "class"
    assert symbols["pkg.base:Child"]["bases"] == ["pkg.base:Base"]
    assert symbols["pkg.base:Child.step"]["kind"] == "method"
    assert symbols["pkg.base:Child.step"]["parent"] == "pkg.base:Child"
    assert symbols["pkg.api:health"]["decorators"] == ["app.get"]
    assert symbols["pkg.cli"]["main_guard"] is True
    assert symbols["pkg.worker"]["runs_on_import"] is True
    assert symbols["pkg.impl"]["runs_on_import"] is False
    assert symbols["tests.test_impl:test_only"]["test"] is True
    assert symbols["pkg.impl:exported"]["test"] is False


@pytest.mark.parametrize(
    ("path", "test"),
    [
        ("tests/support/fixtures.py", True),
        ("map/frontend/test/support/dialog.ts", True),
        ("map/frontend/src/test/dialog.ts", False),
        ("splat/scripts/test/submit_gpu_smoke.sh", False),
        ("pkg/impl.py", False),
    ],
)
def test_a_test_folder_is_a_folder_name_or_a_folder_path(path: str, test: bool) -> None:
    """Count the helpers of a test folder as tests, by its name or its path from the root."""

    assert load_config().is_test(path) is test


def test_references_resolve_imports_reexports_and_methods_through_bases(
    analysis_repo: Path,
) -> None:
    """Point each reference at the symbol that runs, not at the name the caller wrote."""

    edges = _edges(_index(analysis_repo))

    assert ("pkg.cli:main", "pkg.impl:exported", "call") in edges
    assert ("pkg.cli:main", "pkg.base:Child", "call") in edges
    assert ("pkg.cli:main", "?.run", "call") in edges
    assert ("pkg.impl:exported", "pkg.impl:helper", "call") in edges
    assert ("pkg.base:Base.run", "pkg.base:Base.step", "call") in edges
    assert ("pkg.base:Child.unused", "pkg.base:Base.run", "call") in edges
    assert ("pkg.defs", "pkg.defs:build", "read") in edges
    assert ("pkg.cli", "pkg.base", "import") in edges
    assert ("pkg.helpers:countdown", "pkg.helpers:countdown", "call") in edges


def test_references_leave_out_local_names_and_other_packages(analysis_repo: Path) -> None:
    """Drop a parameter that shadows a function, and every name outside the repository."""

    references = _index(analysis_repo).references

    assert not any(ref["caller"] == "pkg.impl:shadowed" for ref in references)
    assert not any(ref["callee"].startswith(("os", "fastapi")) for ref in references)


def test_text_files_reference_modules_paths_and_imported_names(analysis_repo: Path) -> None:
    """Read module names, Python paths, and ``from`` imports in non-Python files."""

    edges = _edges(_index(analysis_repo))

    assert {kind for caller, _, kind in edges if caller.startswith("text:")} == {"text"}
    assert ("text:Dockerfile", "pkg.job:handler", "text") in edges
    assert ("text:deploy.yaml", "pkg.api", "text") in edges
    assert ("text:workspace.yaml", "pkg.defs", "text") in edges
    assert not any(caller == "text:README.md" for caller, _, _ in edges)


def test_mentions_count_the_name_outside_its_own_file(analysis_repo: Path) -> None:
    """Count a name in other tracked files, Markdown included, but not in its own file."""

    symbols = {row["symbol_id"]: row for row in _index(analysis_repo).symbols}

    assert symbols["pkg.impl:dead_root"]["mentions"] == 0
    assert symbols["pkg.impl:dead_leaf"]["mentions"] == 1
    assert symbols["pkg.impl:only_tested"]["mentions"] == 2


def test_mentions_leave_out_the_decisions_log(analysis_repo: Path) -> None:
    """Leave out our decisions log, because its reasons name the orphans that it decides."""

    log = analysis_repo / load_config().decisions_path
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text('{"subject":"pkg.impl:dead_root","reason":"dead_root has no caller."}\n')
    subprocess.run(["git", "-C", str(analysis_repo), "add", str(log)], check=True)

    symbols = {row["symbol_id"]: row for row in _index(analysis_repo).symbols}

    assert symbols["pkg.impl:dead_root"]["mentions"] == 0


def test_write_index_writes_jsonl_rows_and_a_manifest(
    analysis_repo: Path, tmp_path: Path
) -> None:
    """Write one JSON object per line, and a manifest with the commit and the counts."""

    index = _index(analysis_repo)
    output = tmp_path / "out"

    write_index(index, output, commit="abc123")

    symbols = [
        json.loads(line) for line in (output / "symbols.jsonl").read_text().splitlines()
    ]
    manifest = json.loads((output / "manifest.json").read_text())
    assert [row["symbol_id"] for row in symbols] == [row["symbol_id"] for row in index.symbols]
    assert manifest["commit"] == "abc123"
    assert manifest["symbols"] == len(index.symbols)
    assert manifest["references"] == len(index.references)


def test_a_source_hash_changes_only_with_the_lines_of_its_symbol(analysis_repo: Path) -> None:
    """Give each symbol a hash of its own lines, so an edit elsewhere keeps the hash."""

    before = {row["symbol_id"]: row for row in _index(analysis_repo).symbols}
    impl = analysis_repo / "pkg" / "impl.py"
    impl.write_text(impl.read_text().replace("return dead_leaf()", "return dead_leaf() + 0"))

    after = {row["symbol_id"]: row for row in _index(analysis_repo).symbols}

    assert len(before["pkg.impl:dead_root"]["source_hash"]) == 16
    assert (
        after["pkg.impl:dead_root"]["source_hash"]
        != before["pkg.impl:dead_root"]["source_hash"]
    )
    assert (
        after["pkg.impl:exported"]["source_hash"] == before["pkg.impl:exported"]["source_hash"]
    )
    assert after["pkg.impl"]["source_hash"] != before["pkg.impl"]["source_hash"]


def test_a_code_hash_ignores_format_comments_and_docstrings(analysis_repo: Path) -> None:
    """Keep the code hash when only the format, a comment, or a docstring changes."""

    impl = analysis_repo / "pkg" / "impl.py"
    before = {row["symbol_id"]: row for row in _index(analysis_repo).symbols}
    impl.write_text(
        impl.read_text()
        .replace('"""Implement the exported helper."""', '"""Give the exported helper."""')
        .replace('    """Return x.\n\n    More text.\n    """\n', '    """Return x."""\n\n')
        .replace(
            "    return helper(x)\n",
            "    # Ask the helper.\n    return helper(\n        x\n    )\n",
        )
        .replace("def dead_leaf():\n", 'def dead_leaf():\n    "A note."\n')
    )
    reformatted = {row["symbol_id"]: row for row in _index(analysis_repo).symbols}
    impl.write_text(impl.read_text().replace("helper(\n        x\n    )", "helper(x + 1)"))
    edited = {row["symbol_id"]: row for row in _index(analysis_repo).symbols}

    assert len(before["pkg.impl:exported"]["code_hash"]) == 16
    for symbol_id in ("pkg.impl", "pkg.impl:exported", "pkg.impl:dead_leaf"):
        assert reformatted[symbol_id]["source_hash"] != before[symbol_id]["source_hash"]
        assert reformatted[symbol_id]["code_hash"] == before[symbol_id]["code_hash"]
    for symbol_id in ("pkg.impl", "pkg.impl:exported"):
        assert edited[symbol_id]["code_hash"] != reformatted[symbol_id]["code_hash"]
    leaf = "pkg.impl:dead_leaf"
    assert edited[leaf]["code_hash"] == before[leaf]["code_hash"]


def test_a_settings_file_without_a_table_stops_each_command_with_a_clear_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Name the missing table, and exit 2 with that message instead of a traceback."""

    config = tmp_path / "analysis.toml"
    config.write_text(DEFAULT_CONFIG.read_text().replace("[review]", "[old_review]"))

    with pytest.raises(ValueError, match="'review'"):
        load_config(config)
    with pytest.raises(SystemExit) as stop:
        parse_command(["--config", str(config)], "test command")
    assert stop.value.code == 2
    assert "'review'" in capsys.readouterr().err


def test_reading_an_index_of_another_schema_asks_for_a_new_index(
    analysis_repo: Path, tmp_path: Path
) -> None:
    """Stop with a clear error when the index files come from an older schema."""

    output = tmp_path / "out"
    write_index(_index(analysis_repo), output, commit="abc123")
    manifest = json.loads((output / "manifest.json").read_text())
    (output / "manifest.json").write_text(json.dumps({**manifest, "schema": 1}))

    assert manifest["schema"] == SCHEMA_VERSION
    with pytest.raises(ValueError, match="code_index"):
        read_index(output)


def test_the_imports_of_a_dependent_repository_reach_our_code(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Read the imports of another repository's Python files as text references to our code."""

    root = git_repository(
        tmp_path / "ihv",
        {
            "pkg/__init__.py": "",
            "pkg/impl.py": "def only_tested():\n    return 2\n",
            "pkg/checks.py": "def checked():\n    return 1\n",
            "pkg/helpers.py": "def countdown():\n    return 0\n",
        },
    )
    git_repository(
        tmp_path / "other",
        {
            "src/app.py": (
                "from pkg.impl import (\n    only_tested,\n)\n"
                "import pkg.checks\n"
                "from os import path\n"
            ),
            "tests/test_app.py": "from pkg.helpers import countdown\n",
        },
    )
    config = replace(load_config(), dependents=("../other",), languages=("python",))

    index = build_index(root, config)

    edges = _edges(index)
    assert ("text:../other/src/app.py", "pkg.impl:only_tested", "text") in edges
    assert ("text:../other/src/app.py", "pkg.checks", "text") in edges
    assert ("text:../other/tests/test_app.py", "pkg.helpers:countdown", "text") in edges
    assert index.failures == []
    orphans = {
        row["symbol_id"]: row for row in find_orphans(index.symbols, index.references, config)
    }
    assert "pkg.impl:only_tested" not in orphans
    assert orphans["pkg.helpers"]["category"] == "test-only"


def test_a_linked_worktree_finds_a_dependent_beside_the_main_checkout(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Resolve a dependent from the main checkout, so a worktree elsewhere indexes the same."""

    main = git_repository(
        tmp_path / "ihv",
        {"pkg/__init__.py": "", "pkg/impl.py": "def used_elsewhere():\n    return 2\n"},
    )
    git_repository(tmp_path / "other", {"src/app.py": "from pkg.impl import used_elsewhere\n"})
    worktree = tmp_path / "scratch" / "ihv-worktree"
    identity = ["-c", "user.name=test", "-c", "user.email=test@example.com"]
    for command in (
        [*identity, "commit", "-qm", "files"],
        ["worktree", "add", "--detach", str(worktree)],
    ):
        subprocess.run(["git", "-C", str(main), *command], check=True, capture_output=True)
    config = replace(load_config(), dependents=("../other",), languages=("python",))

    index = build_index(worktree, config)

    assert index.failures == []
    assert ("text:../other/src/app.py", "pkg.impl:used_elsewhere", "text") in _edges(index)


def test_an_import_through_a_tracked_folder_link_reaches_the_folder_it_names(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Follow a tracked symlink to a folder, as Python does when a test imports through it."""

    root = git_repository(
        tmp_path / "repo",
        {
            "lib/real-tools/tool.py": "def used():\n    return 1\n",
            "tests/test_tool.py": (
                "from lib.tools import tool\n\n\ndef test_used():\n    assert tool.used()\n"
            ),
        },
    )
    (root / "lib" / "tools").symlink_to("real-tools")
    subprocess.run(["git", "-C", str(root), "add", "lib/tools"], check=True)

    index = build_index(root, replace(load_config(), dependents=(), languages=("python",)))

    assert index.failures == []
    assert ("tests.test_tool:test_used", "lib.real-tools.tool:used", "call") in _edges(index)


def test_an_absolute_folder_link_names_nothing(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Skip a link with an absolute target, because it names a folder on one machine only."""

    root = git_repository(
        tmp_path / "repo",
        {
            "lib/real-tools/tool.py": "def used():\n    return 1\n",
            "tests/test_tool.py": (
                "from lib.tools import tool\n\n\ndef test_used():\n    assert tool.used()\n"
            ),
        },
    )
    (root / "lib" / "tools").symlink_to(root / "lib" / "real-tools")
    subprocess.run(["git", "-C", str(root), "add", "lib/tools"], check=True)

    index = build_index(root, replace(load_config(), dependents=(), languages=("python",)))

    assert ("tests.test_tool:test_used", "lib.real-tools.tool:used", "call") not in _edges(
        index
    )


def test_a_missing_dependent_repository_is_a_failure(analysis_repo: Path) -> None:
    """Name a configured repository that is not there, so the run does not hide it."""

    index = build_index(
        analysis_repo,
        replace(load_config(), dependents=("../missing",), languages=("python",)),
    )

    assert index.failures == [
        {"file": "../missing", "error": "the dependent repository is missing"}
    ]
