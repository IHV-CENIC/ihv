"""Analyze first-party Python duplication, wrappers, and module import fan-in."""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Container, Iterable, Iterator, Sequence
from dataclasses import dataclass
import difflib
from io import StringIO
import itertools
from pathlib import Path
import tokenize


@dataclass(frozen=True)
class FunctionRecord:
    """Describe one function found in a parsed Python module."""

    path: Path
    name: str
    line: int
    body_key: str
    body_source: str
    body_tokens: tuple[str, ...]
    statement_count: int
    is_forwarder: bool


@dataclass(frozen=True)
class SimilarFunctionPair:
    """Describe two same-named functions with similar implementations."""

    score: float
    left: FunctionRecord
    right: FunctionRecord


@dataclass(frozen=True)
class ModuleMetric:
    """Describe one module's size, top-level definitions, and direct importers."""

    path: Path
    importer_count: int
    line_count: int
    definition_count: int


@dataclass(frozen=True)
class MaintainabilityReport:
    """Collect deterministic results from one Python source audit."""

    function_count: int
    duplicate_groups: tuple[tuple[FunctionRecord, ...], ...]
    similar_pairs: tuple[SimilarFunctionPair, ...]
    forwarders: tuple[FunctionRecord, ...]
    modules: tuple[ModuleMetric, ...]
    parse_failures: tuple[tuple[Path, str], ...]


@dataclass(frozen=True)
class _ParsedModule:
    """Retain the facts needed by both function and module analysis."""

    path: Path
    module_name: str
    line_count: int
    definition_count: int
    imports: frozenset[str]
    functions: tuple[FunctionRecord, ...]


def analyze_python_files(
    root: Path,
    paths: Iterable[Path],
    *,
    large_module_lines: int = 180,
    similarity_threshold: float = 0.68,
    similarity_length_ratio: float = 0.65,
) -> MaintainabilityReport:
    """Analyze parseable Python files beneath a shared repository root.

    Args:
        root: Repository root used to render stable relative paths and module names.
        paths: Python source paths to inspect.
        large_module_lines: Minimum line count for module fan-in reporting.
        similarity_threshold: Minimum SequenceMatcher ratio for same-name candidates.
        similarity_length_ratio: Minimum shorter-to-longer source length ratio.

    Returns:
        Deterministically ordered duplication, similarity, forwarder, and fan-in results.
    """

    parsed_modules, parse_failures = _parse_modules(root, paths)
    functions = [function for module in parsed_modules for function in module.functions]

    return MaintainabilityReport(
        function_count=len(functions),
        duplicate_groups=_duplicate_groups(functions),
        similar_pairs=_similar_pairs(
            functions,
            similarity_threshold=similarity_threshold,
            similarity_length_ratio=similarity_length_ratio,
        ),
        forwarders=tuple(
            sorted(
                (function for function in functions if function.is_forwarder),
                key=_function_location,
            )
        ),
        modules=_module_metrics(parsed_modules, large_module_lines=large_module_lines),
        parse_failures=tuple(sorted(parse_failures, key=lambda item: str(item[0]))),
    )


def _parse_modules(
    root: Path,
    paths: Iterable[Path],
) -> tuple[list[_ParsedModule], list[tuple[Path, str]]]:
    """Parse each distinct path once, collecting unreadable files instead of raising."""

    parsed_modules: list[_ParsedModule] = []
    parse_failures: list[tuple[Path, str]] = []
    for path in sorted(set(paths)):
        try:
            parsed_modules.append(_parse_module(root, path))
        except (OSError, SyntaxError, UnicodeDecodeError, ValueError) as error:
            parse_failures.append((_relative_path(root, path), str(error)))
    return parsed_modules, parse_failures


def _duplicate_groups(
    functions: Sequence[FunctionRecord],
) -> tuple[tuple[FunctionRecord, ...], ...]:
    """Group functions that share one normalized body, largest group first.

    A single-statement body is excluded, because a lone `pass`, `return`, or
    delegation repeats across unrelated code without indicating duplication.
    """

    duplicates: dict[str, list[FunctionRecord]] = defaultdict(list)
    for function in functions:
        if function.statement_count >= 2:
            duplicates[function.body_key].append(function)
    groups = [
        tuple(sorted(group, key=_function_location))
        for group in duplicates.values()
        if len(group) > 1
    ]
    groups.sort(key=lambda group: (-len(group), _function_location(group[0])))
    return tuple(groups)


def _similar_pairs(
    functions: Sequence[FunctionRecord],
    *,
    similarity_threshold: float,
    similarity_length_ratio: float,
) -> tuple[SimilarFunctionPair, ...]:
    """Score same-name function pairs close enough to merge, highest score first.

    Only functions that share a name are compared, which keeps the pairwise work
    bounded and matches the case a reader can act on. A body under 120 characters
    is skipped, because a short body matches on shape alone.
    """

    by_name: dict[str, list[FunctionRecord]] = defaultdict(list)
    for function in functions:
        if function.statement_count >= 2 and len(function.body_source) >= 120:
            by_name[function.name].append(function)

    similar_pairs: list[SimilarFunctionPair] = []
    for same_name in by_name.values():
        for left, right in itertools.combinations(same_name, 2):
            score = _similarity_score(
                left,
                right,
                similarity_threshold=similarity_threshold,
                similarity_length_ratio=similarity_length_ratio,
            )
            if score is not None:
                similar_pairs.append(SimilarFunctionPair(score=score, left=left, right=right))
    similar_pairs.sort(
        key=lambda pair: (
            -pair.score,
            _function_location(pair.left),
            _function_location(pair.right),
        )
    )
    return tuple(similar_pairs)


def _similarity_score(
    left: FunctionRecord,
    right: FunctionRecord,
    *,
    similarity_threshold: float,
    similarity_length_ratio: float,
) -> float | None:
    """Return one pair's similarity ratio, or None when it does not qualify.

    An identical body is rejected because `_duplicate_groups` already reports it. A
    length gap is rejected before scoring, and the cheap `quick_ratio` upper bound
    rejects the rest before the full `ratio` runs.
    """

    if left.body_key == right.body_key:
        return None
    shorter = min(len(left.body_tokens), len(right.body_tokens))
    longer = max(len(left.body_tokens), len(right.body_tokens))
    if not longer or shorter / longer < similarity_length_ratio:
        return None
    matcher = difflib.SequenceMatcher(None, left.body_tokens, right.body_tokens)
    if matcher.quick_ratio() < similarity_threshold:
        return None
    score = matcher.ratio()
    return score if score >= similarity_threshold else None


def _module_metrics(
    parsed_modules: Sequence[_ParsedModule],
    *,
    large_module_lines: int,
) -> tuple[ModuleMetric, ...]:
    """Measure import fan-in for large modules, most-imported first, then longest."""

    importers = _importers_by_module(parsed_modules)
    metrics = [
        ModuleMetric(
            path=module.path,
            importer_count=len(importers[module.module_name]),
            line_count=module.line_count,
            definition_count=module.definition_count,
        )
        for module in parsed_modules
        if module.line_count >= large_module_lines
    ]
    metrics.sort(
        key=lambda module: (
            -module.importer_count,
            -module.line_count,
            str(module.path),
        )
    )
    return tuple(metrics)


def _importers_by_module(
    parsed_modules: Sequence[_ParsedModule],
) -> dict[str, set[Path]]:
    """Collect the importing file paths for each parsed module.

    A module nothing imports is absent from the result, so read it with a default.
    """

    known_names = {module.module_name for module in parsed_modules}
    importers: dict[str, set[Path]] = defaultdict(set)
    for importer in parsed_modules:
        for imported_name in importer.imports:
            for module_name in _imported_module_names(imported_name, known_names):
                importers[module_name].add(importer.path)
    return importers


def _imported_module_names(imported_name: str, known_names: Container[str]) -> Iterator[str]:
    """Yield each known module one dotted import name refers to, shortest first.

    An import of `a.b.c` counts toward `a`, `a.b`, and `a.b.c` when those are
    parsed modules, because a package import reaches the parent modules too.
    """

    parts = imported_name.split(".")
    for end in range(1, len(parts) + 1):
        candidate_name = ".".join(parts[:end])
        if candidate_name in known_names:
            yield candidate_name


def render_report(report: MaintainabilityReport, *, similarity_limit: int = 60) -> str:
    """Render one maintainability report as stable terminal-oriented text.

    Args:
        report: Analyzed source facts.
        similarity_limit: Maximum same-name similarity candidates to render.

    Returns:
        Newline-terminated report text.
    """

    lines = [
        f"production_functions={report.function_count}",
        f"parse_failures={len(report.parse_failures)}",
    ]
    for path, error in report.parse_failures:
        lines.append(f"  {path}: {error}")

    lines.append(f"exact_duplicate_groups={len(report.duplicate_groups)}")
    for group in report.duplicate_groups:
        lines.append("DUPLICATE")
        lines.extend(f"  {_function_display(item)}" for item in group)

    lines.append(f"same_name_similarity_candidates={len(report.similar_pairs)}")
    for pair in report.similar_pairs[:similarity_limit]:
        lines.append(f"SIMILAR {pair.score:.3f}")
        lines.append(f"  {_function_display(pair.left)}")
        lines.append(f"  {_function_display(pair.right)}")

    lines.append(f"forwarding_candidates={len(report.forwarders)}")
    lines.extend(f"  {_function_display(item)}" for item in report.forwarders)
    lines.append(f"large_module_fan_in={len(report.modules)}")
    lines.extend(
        f"{module.importer_count:3} imports {module.line_count:4} lines "
        f"{module.definition_count:2} defs  {module.path}"
        for module in report.modules
    )
    return "\n".join(lines) + "\n"


def _parse_module(root: Path, path: Path) -> _ParsedModule:
    """Parse one Python module into function and import analysis facts."""

    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    relative_path = _relative_path(root, path)
    return _ParsedModule(
        path=relative_path,
        module_name=_module_name(relative_path),
        line_count=len(source.splitlines()),
        definition_count=sum(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            for node in tree.body
        ),
        imports=frozenset(_imported_modules(tree)),
        functions=tuple(
            _function_record(relative_path, node)
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ),
    )


def _function_record(
    path: Path,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> FunctionRecord:
    """Build one normalized function record without its leading docstring."""

    body = list(node.body)
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    statement = body[0] if len(body) == 1 else None
    is_forwarder = bool(
        isinstance(statement, ast.Return)
        and isinstance(statement.value, ast.Call)
        or isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Call)
    )
    body_module = ast.Module(body=body, type_ignores=[])
    body_source = ast.unparse(body_module)
    return FunctionRecord(
        path=path,
        name=node.name,
        line=node.lineno,
        body_key=ast.dump(body_module, include_attributes=False),
        body_source=body_source,
        body_tokens=_source_tokens(body_source),
        statement_count=len(body),
        is_forwarder=is_forwarder,
    )


def _relative_path(root: Path, path: Path) -> Path:
    """Return a repository-relative path after resolving both operands."""

    return path.resolve().relative_to(root.resolve())


def _module_name(path: Path) -> str:
    """Convert a repository-relative Python path to its absolute import name."""

    parts = list(path.with_suffix("").parts)
    if parts[:2] == ["mcp", "src"]:
        parts = parts[2:]
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _imported_modules(tree: ast.Module) -> set[str]:
    """Return absolute modules imported anywhere in a parsed source tree."""

    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module)
    return modules


def _source_tokens(source: str) -> tuple[str, ...]:
    """Return semantic Python tokens from normalized function source."""

    ignored = {
        tokenize.ENCODING,
        tokenize.ENDMARKER,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.NEWLINE,
        tokenize.NL,
    }
    return tuple(
        token.string
        for token in tokenize.generate_tokens(StringIO(source).readline)
        if token.type not in ignored
    )


def _function_location(function: FunctionRecord) -> tuple[str, int, str]:
    """Return a stable sort key for one function record."""

    return str(function.path), function.line, function.name


def _function_display(function: FunctionRecord) -> str:
    """Render a function location for terminal output."""

    return f"{function.path}:{function.line}:{function.name}"


__all__ = [
    "FunctionRecord",
    "MaintainabilityReport",
    "ModuleMetric",
    "SimilarFunctionPair",
    "analyze_python_files",
    "render_report",
]
