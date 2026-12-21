"""Index the Python symbols of the repository and the references between them.

Run ``python3 -m dev.analysis.code_index`` from the repository root. The command reads the
tracked first-party Python files that ``dev.tools.python_sources`` selects, the code cells of
the tracked notebooks, and the tracked text files that ``dev/analysis/analysis.toml`` names.
A notebook is a module that runs from top to bottom. The index leaves out its IPython code:
each line that starts with ``%`` or ``!``, and each cell whose ``%%`` cell magic runs
another language, such as ``%%bash``. The body of ``%%time`` and other Python cell magics
stays.
These lines stay blank, so the line numbers of a notebook count the lines of its code
cells. The command writes three files to the output folder of that configuration:

- ``symbols.jsonl``: one record for each module, class, function, and method
- ``references.jsonl``: one record for each reference from a caller to a callee. The
  records with the kind ``call`` are the call graph.
- ``manifest.json``: the schema version, the commit, the counts, and the files that did
  not parse

``python3 -m dev.analysis.orphans`` reads these files.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tomllib
from typing import Any

from dev.analysis.python_symbols import RawReference, read_module
from dev.analysis.symbol_table import SymbolTable, text_candidates
from dev.tools.python_maintainability import CrossNameThresholds
from dev.tools.python_source_facts import module_name
from dev.tools.python_sources import tracked_python_paths, tracked_source_paths

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = Path(__file__).with_name("analysis.toml")
SCHEMA_VERSION = 3

_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# IPython cell magics whose cell body is Python.
_PYTHON_CELL_MAGICS = frozenset({"%%time", "%%timeit", "%%capture", "%%prun"})


@dataclass(frozen=True)
class DuplicateSettings:
    """The settings of the duplicate report.

    Attributes:
        include_tests: Compare the functions of the test files too.
        similarity: The lowest ratio of a pair of functions with one name.
        length_ratio: The lowest length ratio of a pair of functions with one name.
        cross_name: The limits of a pair of functions with other names.
    """

    include_tests: bool
    similarity: float
    length_ratio: float
    cross_name: CrossNameThresholds


@dataclass(frozen=True)
class AnalysisConfig:
    """The settings of the analysis commands of ``dev/analysis/``.

    Path patterns match repository-relative paths, as ``matches`` describes.

    Attributes:
        output_dir: Folder for the generated files, relative to the repository root.
        test_dirs: A file is a test file when a folder of its path has one of these names.
        test_files: A file is a test file when its name matches one of these patterns.
            Pytest collects these files, so they are the entrypoints of the test suite.
        text_files: Tracked files other than Python whose names refer to code.
        text_exclude: Text files to leave out, such as documents and records.
        mention_exclude: Files that the name mention counts leave out.
        max_text_bytes: Larger text files are left out.
        registration_decorators: Decorators that register a function with a framework,
            which then calls it by itself.
        test_functions: Names of the test functions and test methods that pytest collects.
        test_classes: Names of the test classes that pytest collects.
        test_case_bases: Bases that make a class a test class, such as ``TestCase``,
            matched on the last part of the base name.
        hook_functions: Names of module functions that a framework calls by name, such as
            the ``pytest_*`` hooks of a plugin.
        hook_methods: Names of methods that a framework calls by name, such as
            ``setup_method``.
        inert_bases: Base classes that call none of the methods of a subclass, matched on
            the last part of the base name.
        entry_modules: Modules that run for reasons that the scan cannot see.
        entry_symbols: Symbol IDs that run for reasons that the scan cannot see.
        decisions_path: The tracked decisions log, relative to the repository root.
        batch_size: The most orphans in one review batch.
        source_lines: The most source lines that a review batch shows for one orphan.
        duplicates: The settings of the duplicate report.
    """

    output_dir: Path
    test_dirs: tuple[str, ...]
    test_files: tuple[str, ...]
    text_files: tuple[str, ...]
    text_exclude: tuple[str, ...]
    mention_exclude: tuple[str, ...]
    max_text_bytes: int
    registration_decorators: tuple[str, ...]
    test_functions: tuple[str, ...]
    test_classes: tuple[str, ...]
    test_case_bases: tuple[str, ...]
    hook_functions: tuple[str, ...]
    hook_methods: tuple[str, ...]
    inert_bases: tuple[str, ...]
    entry_modules: tuple[str, ...]
    entry_symbols: tuple[str, ...]
    decisions_path: Path
    batch_size: int
    source_lines: int
    duplicates: DuplicateSettings

    def is_test(self, path: str) -> bool:
        """Return whether a repository-relative path belongs to the test suite."""

        pure = PurePosixPath(path)
        return any(part in self.test_dirs for part in pure.parts[:-1]) or self.is_test_entry(
            path
        )

    def is_test_entry(self, path: str) -> bool:
        """Return whether pytest collects a repository-relative path."""

        return matches(PurePosixPath(path).name, self.test_files)


def matches(value: str, patterns: Iterable[str]) -> bool:
    """Return whether a path or a name matches one of the settings patterns.

    The patterns use ``fnmatch`` syntax with case, on every platform. ``*`` also
    matches ``/``, so ``*.yaml`` matches a YAML file in any folder.
    """

    return any(fnmatchcase(value, pattern) for pattern in patterns)


def load_config(path: Path = DEFAULT_CONFIG) -> AnalysisConfig:
    """Read the analysis settings from a TOML file.

    Args:
        path: The settings file. The default is ``dev/analysis/analysis.toml``.

    Returns:
        The settings.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid TOML, or a table or a setting is missing. The
            message names the missing table or setting.
    """

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    try:
        return _settings(data)
    except KeyError as error:
        raise ValueError(f"{path} has no table or setting {error.args[0]!r}") from error


def _settings(data: dict[str, Any]) -> AnalysisConfig:
    """Return the settings of the parsed TOML tables of ``analysis.toml``."""

    files = data["files"]
    entrypoints = data["entrypoints"]
    review = data["review"]
    duplicates = data["duplicates"]
    same_name = duplicates["same_name"]
    cross_name = duplicates["cross_name"]
    return AnalysisConfig(
        output_dir=Path(data["output"]["dir"]),
        test_dirs=tuple(files["test_dirs"]),
        test_files=tuple(files["test_files"]),
        text_files=tuple(files["text_files"]),
        text_exclude=tuple(files["text_exclude"]),
        mention_exclude=tuple(files["mention_exclude"]),
        max_text_bytes=int(files["max_text_bytes"]),
        registration_decorators=tuple(entrypoints["registration_decorators"]),
        test_functions=tuple(entrypoints["test_functions"]),
        test_classes=tuple(entrypoints["test_classes"]),
        test_case_bases=tuple(entrypoints["test_case_bases"]),
        hook_functions=tuple(entrypoints["hook_functions"]),
        hook_methods=tuple(entrypoints["hook_methods"]),
        inert_bases=tuple(entrypoints["inert_bases"]),
        entry_modules=tuple(entrypoints["modules"]),
        entry_symbols=tuple(entrypoints["symbols"]),
        decisions_path=Path(review["decisions"]),
        batch_size=int(review["batch_size"]),
        source_lines=int(review["source_lines"]),
        duplicates=DuplicateSettings(
            include_tests=bool(duplicates["include_tests"]),
            similarity=float(same_name["similarity"]),
            length_ratio=float(same_name["length_ratio"]),
            cross_name=CrossNameThresholds(
                min_tokens=int(cross_name["min_tokens"]),
                length_ratio=float(cross_name["length_ratio"]),
                shingle_jaccard=float(cross_name["shingle_jaccard"]),
                similarity=float(cross_name["similarity"]),
            ),
        ),
    )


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
    """Index the tracked Python and text files of one repository.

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
    paths = [
        *tracked_python_paths(root, include_tests=True),
        *tracked_source_paths(root, "*.ipynb", include_tests=True),
    ]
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
    table = SymbolTable(symbols)
    for row in symbols:
        if row["kind"] == "class":
            row["bases"] = table.resolved_bases(row["symbol_id"])
    references = _references(table, raw_references)
    references.extend(_text_references(root, config, table))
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


def source_hash(lines: Sequence[str]) -> str:
    """Return the first 16 hex digits of the SHA-256 hash of some source lines.

    ``symbols.jsonl`` holds this hash of the lines of each symbol, so a later run can
    see that the code of a symbol changed.
    """

    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]


def read_manifest(output_dir: Path) -> dict[str, Any]:
    """Read the manifest that ``write_index`` wrote, and check its schema version.

    Args:
        output_dir: Folder of the index files.

    Returns:
        The manifest, with the schema version, the commit, the counts, and the failures.

    Raises:
        OSError: If the manifest cannot be read.
        ValueError: If the manifest names another schema version than this code writes.
    """

    manifest: dict[str, Any] = json.loads(
        (output_dir / "manifest.json").read_text(encoding="utf-8")
    )
    if manifest.get("schema") != SCHEMA_VERSION:
        raise ValueError(
            f"{output_dir / 'manifest.json'} has schema {manifest.get('schema')}, not "
            f"{SCHEMA_VERSION}. Run python3 -m dev.analysis.code_index again."
        )
    return manifest


def read_index(output_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read the symbols and references that ``write_index`` wrote.

    Args:
        output_dir: Folder of the index files.

    Returns:
        The symbol records and the reference records.

    Raises:
        OSError: If a file cannot be read.
        ValueError: If the manifest names another schema version than this code writes.
    """

    read_manifest(output_dir)
    return read_jsonl(output_dir / "symbols.jsonl"), read_jsonl(
        output_dir / "references.jsonl"
    )


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read the records of one JSON Lines file.

    Args:
        path: The file to read.

    Returns:
        One record for each line that is not blank.

    Raises:
        OSError: If the file cannot be read.
        json.JSONDecodeError: If a line is not valid JSON.
    """

    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(
    path: Path, rows: Iterable[Mapping[str, Any]], *, append: bool = False
) -> None:
    """Write one compact JSON object for each record, one record on each line.

    Args:
        path: The file to write.
        rows: The records to write.
        append: Add the records at the end of the file. Else the file is replaced.
    """

    with path.open("a" if append else "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, separators=(",", ":")) + "\n")


def parse_command(
    argv: Sequence[str] | None,
    description: str,
    add_arguments: Callable[[argparse.ArgumentParser], None] | None = None,
) -> tuple[AnalysisConfig, Path, argparse.Namespace]:
    """Read the ``--config`` and ``--output`` options that all analysis commands take.

    Args:
        argv: Command-line arguments, or ``None`` for ``sys.argv``.
        description: The command description for ``--help``.
        add_arguments: Adds the other arguments of one command to the parser.

    Returns:
        The settings, the output folder, and all parsed arguments. The output folder is
        ``--output``, or the folder of the settings below the repository root.

    Raises:
        SystemExit: With code 2, when the settings file cannot be read or misses a setting.
    """

    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path)
    if add_arguments is not None:
        add_arguments(parser)
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
    except (OSError, ValueError) as error:
        parser.error(f"cannot read the settings: {error}")
    return config, args.output or ROOT / config.output_dir, args


def current_commit(root: Path) -> str:
    """Return the commit that a new index describes.

    Args:
        root: Repository root.

    Returns:
        The ``HEAD`` commit, with ``-dirty`` when tracked files have changes.

    Raises:
        subprocess.CalledProcessError: If ``git`` fails, such as outside a repository.
    """

    def git(*arguments: str) -> str:
        return subprocess.run(
            ["git", "-C", str(root), *arguments], check=True, capture_output=True, text=True
        ).stdout.strip()

    commit = git("rev-parse", "HEAD")
    return (
        f"{commit}-dirty" if git("status", "--porcelain", "--untracked-files=no") else commit
    )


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
    root: Path, config: AnalysisConfig, table: SymbolTable
) -> list[dict[str, Any]]:
    """Resolve the module names, paths, and imports in the configured text files.

    Each reference has the kind ``text``. An attribute that the table cannot resolve does
    not become a ``?.name`` callee, because a text file names modules and symbols, not
    the attributes of objects.
    """

    references: list[dict[str, Any]] = []
    for file, text in _tracked_texts(root, config, config.text_files, config.text_exclude):
        if file.endswith(".py"):
            continue
        seen: set[str] = set()
        for number, line in enumerate(text.splitlines(), start=1):
            for candidate in sorted(text_candidates(line)):
                for callee, _ in table.targets(candidate, "text", importer=f"text:{file}"):
                    if not callee.startswith("?.") and callee not in seen:
                        seen.add(callee)
                        references.append(
                            _reference_record(f"text:{file}", callee, "text", file, number)
                        )
    return references


def _count_mentions(
    root: Path, config: AnalysisConfig, symbols: list[dict[str, Any]], sources: dict[str, str]
) -> None:
    """Set ``mentions``: how often each symbol's name appears in other tracked files.

    The count leaves out the decisions log, because its reasons name the orphans that it
    decides.
    """

    names = {row["name"] for row in symbols}
    total: Counter[str] = Counter()
    own_counts: dict[str, Counter[str]] = {}
    exclude = (*config.mention_exclude, config.decisions_path.as_posix())
    for file, text in _tracked_texts(root, config, ("*",), exclude, sources):
        counts = Counter(word for word in _WORD.findall(text) if word in names)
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
