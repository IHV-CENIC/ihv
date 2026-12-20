"""Check the symbol records and resolved references that the code index writes."""

import json
from pathlib import Path

from dev.analysis.code_index import CodeIndex, build_index, load_config, write_index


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
