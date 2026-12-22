"""Index the symbols of the repository and the references between them.

Run ``python3 -m dev.analysis.code_index`` from the repository root. The ``languages``
setting of ``dev/analysis/analysis.toml`` selects the languages. For Python, the command
reads the tracked first-party Python files that ``dev.tools.python_sources`` selects, the
code cells of the tracked notebooks, the tracked text files that the settings name, and the
imports of the tracked Python files of each configured dependent repository. For TypeScript,
``dev.analysis.typescript_symbols`` reads the tracked files of each configured project. For
shell, ``dev.analysis.shell_symbols`` reads the tracked scripts. Their paths resolve in the
symbol table, so a Python string, a text file, or a script that names a script reaches it.
A script also stays a text file, so its Python references keep the caller ``text:<path>``.
A notebook is a module that runs from top to bottom. The index leaves out its IPython code:
each line that starts with ``%`` or ``!``, and each cell whose ``%%`` cell magic runs
another language, such as ``%%bash``. The body of ``%%time`` and other Python cell magics
stays.
These lines stay blank, so the line numbers of a notebook count the lines of its code
cells. The command writes three files to the output folder of that configuration:

- ``symbols.jsonl``: one record for each module, class, function, and method. A TypeScript
  record has the same fields, the language ``typescript``, and also the kinds ``variable``
  and ``type``. A shell record has the language ``shell``: a script is a ``module`` with
  its path as ID, and each of its functions is a ``function``.
- ``references.jsonl``: one record for each reference from a caller to a callee. The
  records with the kind ``call`` are the call graph.
- ``manifest.json``: the schema version, the commit, the counts, and the files that did
  not parse

``python3 -m dev.analysis.orphans`` reads these files.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

from dev.analysis.python_symbols import RawReference, read_module
from dev.analysis.records import (
    ROOT,
    SCHEMA_VERSION,
    attribute_name,
    current_commit,
    parse_command,
    source_hash,
    text_caller,
    write_jsonl,
)
from dev.analysis.settings import AnalysisConfig, matches
from dev.analysis.shell_symbols import read_shell, shell_calls
from dev.analysis.symbol_table import SymbolTable, text_candidates
from dev.analysis.typescript_symbols import index_typescript
from dev.tools.python_source_facts import module_name
from dev.tools.python_sources import tracked_python_paths, tracked_source_paths


_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# A name with dots, dashes, or colons, such as a script ``run.sh`` or a shell function.
_LONG_WORD = re.compile(r"[A-Za-z_][\w.:-]*\w")
# IPython cell magics whose cell body is Python.
_PYTHON_CELL_MAGICS = frozenset({"%%time", "%%timeit", "%%capture", "%%prun"})


@dataclass(frozen=True)
class CodeIndex:
    """The symbol and reference records of one repository.

    Attributes:
        symbols: Symbol records in file order, each module before its members.
        references: Reference records with ``caller``, ``callee``, ``kind``, ``file``, and
            ``line``. A text file is the caller ``text:<path>``.
        failures: Files that could not be read or parsed, with the error.
    """

    symbols: list[dict[str, Any]]
    references: list[dict[str, Any]]
    failures: list[dict[str, str]]


def build_index(root: Path, config: AnalysisConfig) -> CodeIndex:
    """Index the tracked files of the configured languages of one repository.

    Args:
        root: Repository root.
        config: Analysis settings.

    Returns:
        The symbols, the resolved references, and the files that failed.
    """

    symbols: list[dict[str, Any]] = []
    raw_references: list[tuple[str, RawReference]] = []
    sources: dict[str, str] = {}
    failures: list[dict[str, str]] = []
    paths = (
        [
            *tracked_python_paths(root, include_tests=True),
            *tracked_source_paths(root, "*.ipynb", include_tests=True),
        ]
        if "python" in config.languages
        else []
    )
    for path in paths:
        file = path.relative_to(root).as_posix()
        notebook = file.endswith(".ipynb")
        try:
            text = path.read_text(encoding="utf-8")
            code = python_code(file, text)
            tree = ast.parse(code, filename=file)
        except (OSError, SyntaxError, UnicodeDecodeError, ValueError) as error:
            failures.append({"file": file, "error": str(error)})
            continue
        sources[file] = text
        facts = read_module(module_name(Path(file)), file, tree, test=config.is_test(file))
        facts.symbols[0]["runs_on_import"] = facts.symbols[0]["runs_on_import"] or notebook
        lines = code.splitlines()
        for row in facts.symbols:
            row["source_hash"] = source_hash(lines[row["start_line"] - 1 : row["end_line"]])
        symbols.extend(facts.symbols)
        raw_references.extend((file, reference) for reference in facts.references)
    shell = read_shell(root, config) if "shell" in config.languages else None
    # Only the scripts join the table: a shell function is never a Python attribute.
    scripts = [row for row in shell.symbols if row["kind"] == "module"] if shell else []
    table = SymbolTable([*symbols, *scripts], links=_folder_links(root))
    for row in symbols:
        if row["kind"] == "class":
            row["bases"] = table.resolved_bases(row["symbol_id"])
    references = _references(table, raw_references)
    references.extend(_text_references(root, config, table, shell.sources if shell else {}))
    references.extend(_dependent_references(root, config, table, failures))
    if shell is not None:
        script_references = _references(table, shell.paths)
        imports = [ref for ref in script_references if ref["kind"] == "import"]
        references.extend(script_references)
        references.extend(shell_calls(shell.symbols, shell.words, imports))
        symbols.extend(shell.symbols)
        failures.extend(shell.failures)
        sources.update(shell.sources)
    if "typescript" in config.languages:
        typescript = index_typescript(root, config)
        symbols.extend(typescript.symbols)
        references.extend(typescript.references)
        failures.extend(typescript.failures)
        sources.update(typescript.sources)
    _count_mentions(root, config, symbols, sources)
    return CodeIndex(symbols, references, failures)


def write_index(index: CodeIndex, output_dir: Path, *, commit: str) -> None:
    """Write the index as JSON Lines files and a manifest.

    Args:
        index: The index to write.
        output_dir: Folder for the files. It is created when missing.
        commit: The commit that the index describes.
    """

    output_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(output_dir / "symbols.jsonl", index.symbols)
    write_jsonl(output_dir / "references.jsonl", index.references)
    manifest = {
        "schema": SCHEMA_VERSION,
        "commit": commit,
        "symbols": len(index.symbols),
        "references": len(index.references),
        "failures": index.failures,
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main(argv: Sequence[str] | None = None) -> int:
    """Index the repository and print the counts.

    Args:
        argv: Command-line arguments. ``--config`` selects the settings file and
            ``--output`` replaces its output folder.

    Returns:
        0 when every file parsed, else 1.
    """

    config, output, _ = parse_command(argv, __doc__.split("\n", 1)[0])
    index = build_index(ROOT, config)
    write_index(index, output, commit=current_commit(ROOT))
    print(
        f"{len(index.symbols)} symbols and {len(index.references)} references in {output}; "
        f"{len(index.failures)} files failed"
    )
    for failure in index.failures:
        print(f"failed: {failure['file']}: {failure['error']}", file=sys.stderr)
    return 1 if index.failures else 0


def python_code(file: str, text: str) -> str:
    """Return the Python source of a tracked file: the code cells of a notebook, else the text.

    Raises:
        ValueError: If a notebook is not valid JSON.
    """

    return _notebook_code(text) if file.endswith(".ipynb") else text


def _notebook_code(text: str) -> str:
    """Return the code cells of a notebook as one Python source, without IPython code.

    Raises:
        ValueError: If the notebook is not valid JSON.
    """

    lines: list[str] = []
    for cell in json.loads(text).get("cells", []):
        if cell.get("cell_type") != "code":
            continue
        source = cell.get("source", "")
        cell_lines = ("".join(source) if isinstance(source, list) else source).splitlines()
        magic = cell_lines[0].split()[0] if cell_lines and cell_lines[0].strip() else ""
        other_language = magic.startswith("%%") and magic not in _PYTHON_CELL_MAGICS
        for line in cell_lines:
            lines.append(
                "" if other_language or line.lstrip().startswith(("%", "!")) else line
            )
    return "\n".join(lines) + "\n"


def _references(
    table: SymbolTable, raw_references: list[tuple[str, RawReference]]
) -> list[dict[str, Any]]:
    """Resolve raw references, keeping one record for each caller, callee, kind, and line."""

    seen: set[tuple[str, str, str, int]] = set()
    references: list[dict[str, Any]] = []
    for file, reference in raw_references:
        for callee, kind in table.targets(
            reference.candidate, reference.kind, importer=reference.caller
        ):
            key = (reference.caller, callee, kind, reference.line)
            if key not in seen:
                seen.add(key)
                references.append(
                    _reference_record(reference.caller, callee, kind, file, reference.line)
                )
    return references


def _reference_record(
    caller: str, callee: str, kind: str, file: str, line: int
) -> dict[str, Any]:
    """Build one record of ``references.jsonl``."""

    return {"caller": caller, "callee": callee, "kind": kind, "file": file, "line": line}


def _text_references(
    root: Path, config: AnalysisConfig, table: SymbolTable, scripts: Collection[str] = ()
) -> list[dict[str, Any]]:
    """Resolve the module names, paths, and imports in the configured text files.

    Each reference has the kind ``text``. An attribute that the table cannot resolve does
    not become a ``?.name`` callee, because a text file names modules and symbols, not
    the attributes of objects. In the indexed ``scripts``, a path that ends in ``.sh`` is
    left out, because the script and its functions are the callers of that path.
    """

    references: list[dict[str, Any]] = []
    for file, text in _tracked_texts(root, config, config.text_files, config.text_exclude):
        if file.endswith(".py"):
            continue
        seen: set[str] = set()
        for number, line in enumerate(text.splitlines(), start=1):
            for candidate in sorted(text_candidates(line)):
                if file in scripts and candidate.endswith(".sh"):
                    continue
                for callee, _ in table.targets(candidate, "text", importer=text_caller(file)):
                    if attribute_name(callee) is None and callee not in seen:
                        seen.add(callee)
                        references.append(
                            _reference_record(text_caller(file), callee, "text", file, number)
                        )
    return references


def _folder_links(root: Path) -> dict[str, str]:
    """Return the path of each tracked symlink to a folder, and of the folder it names.

    Python imports a module through such a link, as ``vision/label_studio`` names
    ``vision/label-studio/tools``. A link to a file, to the repository root, or to a place
    outside the repository names nothing. So does a link with an absolute target, because it
    names a folder on one machine only.

    Raises:
        subprocess.CalledProcessError: If ``git`` fails, such as outside a repository.
    """

    listing = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-s", "-z"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    base = root.resolve()
    links: dict[str, str] = {}
    for entry in filter(None, listing.split("\0")):
        facts, _, path = entry.partition("\t")
        if not facts.startswith("120000 ") or Path(os.readlink(root / path)).is_absolute():
            continue
        target = (root / path).resolve()
        if target.is_dir() and target != base and target.is_relative_to(base):
            links[path] = target.relative_to(base).as_posix()
    return links


def _main_checkout(root: Path) -> Path:
    """Return the root of the main checkout, whose Git folder each linked worktree shares.

    Raises:
        subprocess.CalledProcessError: If ``git`` fails, such as outside a repository.
    """

    common = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return Path(common).parent


def _dependent_references(
    root: Path, config: AnalysisConfig, table: SymbolTable, failures: list[dict[str, str]]
) -> list[dict[str, Any]]:
    """Resolve the imports of the tracked Python files of each dependent repository.

    Each path is relative to the main checkout, so a linked worktree in another folder finds
    the same repository. Each file is the caller ``text:<dependent>/<path>``, so the orphan
    report starts from it as from one of our text files. Its tests are test callers. A path
    without a Git repository and a file that does not parse are failures.

    Raises:
        subprocess.CalledProcessError: If ``git`` cannot name the main checkout.
    """

    references: list[dict[str, Any]] = []
    main = _main_checkout(root) if config.dependents else root
    for dependent in config.dependents:
        folder = main / dependent
        if not (folder / ".git").exists():
            failures.append(
                {"file": dependent, "error": "the dependent repository is missing"}
            )
            continue
        for path in tracked_source_paths(folder, "*.py", include_tests=True):
            file = f"{dependent}/{path.relative_to(folder).as_posix()}"
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=file)
            except (OSError, SyntaxError, UnicodeDecodeError, ValueError) as error:
                failures.append({"file": file, "error": str(error)})
                continue
            seen: set[str] = set()
            for node in ast.walk(tree):
                if not isinstance(node, (ast.Import, ast.ImportFrom)):
                    continue
                for candidate in _absolute_imports(node):
                    for callee, _ in table.targets(candidate, "text"):
                        if attribute_name(callee) is None and callee not in seen:
                            seen.add(callee)
                            references.append(
                                _reference_record(
                                    text_caller(file), callee, "text", file, node.lineno
                                )
                            )
    return references


def _absolute_imports(node: ast.Import | ast.ImportFrom) -> list[str]:
    """Return the modules and names that one import statement imports, if it is absolute."""

    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if node.module is None or node.level:
        return []
    names = [f"{node.module}.{alias.name}" for alias in node.names if alias.name != "*"]
    return [node.module, *names]


def _count_mentions(
    root: Path, config: AnalysisConfig, symbols: list[dict[str, Any]], sources: dict[str, str]
) -> None:
    """Set ``mentions``: how often each symbol's name appears in other tracked files.

    The count leaves out the decisions log, because its reasons name the orphans that it
    decides. A name with dots, dashes, or colons, such as ``run.sh``, counts as one word.
    """

    names = {row["name"] for row in symbols}
    long_names = {name for name in names if not _WORD.fullmatch(name)}
    total: Counter[str] = Counter()
    own_counts: dict[str, Counter[str]] = {}
    exclude = (*config.mention_exclude, config.decisions_path.as_posix())
    for file, text in _tracked_texts(root, config, ("*",), exclude, sources):
        counts = Counter(word for word in _WORD.findall(text) if word in names)
        if long_names:
            counts.update(word for word in _LONG_WORD.findall(text) if word in long_names)
        total.update(counts)
        if file in sources:
            own_counts[file] = counts
    for row in symbols:
        name = row["name"]
        row["mentions"] = total[name] - own_counts.get(row["file"], Counter())[name]


def _tracked_texts(
    root: Path,
    config: AnalysisConfig,
    include: Sequence[str],
    exclude: Sequence[str],
    cache: dict[str, str] | None = None,
) -> list[tuple[str, str]]:
    """Return the path and text of each tracked file that the patterns select.

    Files that are larger than ``max_text_bytes`` or that are not UTF-8 text are left out.
    """

    texts: list[tuple[str, str]] = []
    for path in tracked_source_paths(root, "*", include_tests=True):
        file = path.relative_to(root).as_posix()
        if not matches(file, include) or matches(file, exclude):
            continue
        if cache is not None and file in cache:
            texts.append((file, cache[file]))
            continue
        try:
            if path.stat().st_size > config.max_text_bytes:
                continue
            texts.append((file, path.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError):
            continue
    return texts


if __name__ == "__main__":
    raise SystemExit(main())
