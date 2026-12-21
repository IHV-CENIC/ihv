"""Analyze first-party Python duplication, wrappers, and module import fan-in.

``compare_functions`` finds equal and near-equal bodies in the function records of one
language. ``analyze_python_files`` gives it the Python records, and the duplicate report of
``dev.analysis`` also gives it TypeScript records.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Container, Iterable, Iterator, Sequence
from dataclasses import dataclass
import difflib
import itertools
from pathlib import Path
from typing import NamedTuple

import dev.tools.python_source_facts as _source_facts
from dev.tools.python_source_facts import FunctionRecord as FunctionRecord


@dataclass(frozen=True)
class SimilarFunctionPair:
    """Describe two same-named functions with similar implementations."""

    score: float
    left: FunctionRecord
    right: FunctionRecord


@dataclass(frozen=True)
class CrossNameThresholds:
    """Set the limits for pairs of functions with other names and near-equal bodies.

    Attributes:
        min_tokens: A body with fewer tokens is left out, because it matches on shape alone.
        length_ratio: The lowest token count of the shorter body over that of the longer.
        shingle_jaccard: The lowest Jaccard index of the three-token shingles of two bodies.
        similarity: The lowest ``difflib.SequenceMatcher`` ratio of two body token lists.
    """

    min_tokens: int = 35
    length_ratio: float = 0.72
    shingle_jaccard: float = 0.56
    similarity: float = 0.72


@dataclass(frozen=True)
class ModuleMetric:
    """Describe one module's size, top-level definitions, and direct importers."""

    path: Path
    importer_count: int
    line_count: int
    definition_count: int


@dataclass(frozen=True)
class FunctionComparison:
    """Hold the links that one comparison finds between function bodies.

    Attributes:
        duplicate_groups: Groups of functions with one body, the largest group first.
        similar_pairs: Pairs of functions with one name and near-equal bodies.
        cross_name_pairs: Pairs of functions with other names and near-equal bodies.
    """

    duplicate_groups: tuple[tuple[FunctionRecord, ...], ...]
    similar_pairs: tuple[SimilarFunctionPair, ...]
    cross_name_pairs: tuple[SimilarFunctionPair, ...]


Renamer = Callable[[FunctionRecord], tuple[str, ...]]


def _python_renamed(function: FunctionRecord) -> tuple[str, ...]:
    """Return the renamed tokens of a Python body, from its normalized source."""

    return _source_facts.renamed_tokens(function.body_source)


@dataclass(frozen=True)
class MaintainabilityReport:
    """Collect deterministic results from one Python source audit."""

    function_count: int
    duplicate_groups: tuple[tuple[FunctionRecord, ...], ...]
    similar_pairs: tuple[SimilarFunctionPair, ...]
    cross_name_pairs: tuple[SimilarFunctionPair, ...]
    forwarders: tuple[FunctionRecord, ...]
    modules: tuple[ModuleMetric, ...]
    parse_failures: tuple[tuple[Path, str], ...]


def analyze_python_files(
    root: Path,
    paths: Iterable[Path],
    *,
    large_module_lines: int = 180,
    similarity_threshold: float = 0.68,
    similarity_length_ratio: float = 0.65,
    cross_name: CrossNameThresholds | None = None,
) -> MaintainabilityReport:
    """Analyze parseable Python files beneath a shared repository root.

    Args:
        root: Repository root used to render stable relative paths and module names.
        paths: Python source paths to inspect.
        large_module_lines: Minimum line count for module fan-in reporting.
        similarity_threshold: Minimum SequenceMatcher ratio for same-name candidates.
        similarity_length_ratio: Minimum shorter-to-longer source length ratio.
        cross_name: Limits for pairs of functions with other names. ``None`` skips this
            scan, which compares many more pairs than the same-name scan.

    Returns:
        Deterministically ordered duplication, similarity, forwarder, and fan-in results.
    """

    parsed_modules, parse_failures = _source_facts.parse_modules(root, paths)
    functions = [function for module in parsed_modules for function in module.functions]
    comparison = compare_functions(
        functions,
        similarity_threshold=similarity_threshold,
        similarity_length_ratio=similarity_length_ratio,
        cross_name=cross_name,
    )

    return MaintainabilityReport(
        function_count=len(functions),
        duplicate_groups=comparison.duplicate_groups,
        similar_pairs=comparison.similar_pairs,
        cross_name_pairs=comparison.cross_name_pairs,
        forwarders=tuple(
            sorted(
                (function for function in functions if function.is_forwarder),
                key=_function_location,
            )
        ),
        modules=_module_metrics(parsed_modules, large_module_lines=large_module_lines),
        parse_failures=tuple(sorted(parse_failures, key=lambda item: str(item[0]))),
    )


def compare_functions(
    functions: Sequence[FunctionRecord],
    *,
    similarity_threshold: float = 0.68,
    similarity_length_ratio: float = 0.65,
    cross_name: CrossNameThresholds | None = None,
    renamed: Renamer = _python_renamed,
) -> FunctionComparison:
    """Find the equal and near-equal bodies among functions of one language.

    The scans read only the body facts of each record: ``body_key``, ``body_tokens``,
    ``body_source``, and ``statement_count``. A language gives these facts without format
    and comments, so the records of one call must come from one language.

    Args:
        functions: The functions to compare.
        similarity_threshold: Minimum SequenceMatcher ratio for same-name candidates.
        similarity_length_ratio: Minimum shorter-to-longer token count ratio.
        cross_name: Limits for pairs of functions with other names. ``None`` skips this
            scan, which compares many more pairs than the same-name scan.
        renamed: Return the body tokens of a function with its names numbered, for the
            cross-name scan. The default reads ``body_source`` as Python.

    Returns:
        The exact groups, the same-name pairs, and the cross-name pairs, in a stable order.
    """

    return FunctionComparison(
        duplicate_groups=_duplicate_groups(functions),
        similar_pairs=_similar_pairs(
            functions,
            similarity_threshold=similarity_threshold,
            similarity_length_ratio=similarity_length_ratio,
        ),
        cross_name_pairs=(
            _cross_name_pairs(functions, cross_name, renamed) if cross_name is not None else ()
        ),
    )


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

    An identical body is rejected because `_duplicate_groups` already reports it, and
    so is a function nested in the other. A length gap is rejected before scoring.
    """

    if left.body_key == right.body_key or _nested(left, right):
        return None
    shorter = min(len(left.body_tokens), len(right.body_tokens))
    longer = max(len(left.body_tokens), len(right.body_tokens))
    if not longer or shorter / longer < similarity_length_ratio:
        return None
    return _token_ratio(left.body_tokens, right.body_tokens, similarity_threshold)


def _cross_name_pairs(
    functions: Sequence[FunctionRecord], thresholds: CrossNameThresholds, renamed: Renamer
) -> tuple[SimilarFunctionPair, ...]:
    """Score pairs of functions with other names and near-equal bodies, highest first.

    The scan compares each pair two times: on the body tokens and on the tokens of
    ``renamed``, which number the names. A pair qualifies when one comparison
    passes, with the higher score. A comparison passes three checks in order of cost:
    the Jaccard index of the three-token shingles, the ``quick_ratio`` upper bound,
    and the full ``ratio``. The renamed comparison finds copies that differ only in
    their names. The plain comparison keeps copies whose statements moved, because
    a move changes the first-use order of the names.

    The scan sorts the bodies by token count, which renaming keeps, so the scan for
    one body stops at the first body that the length ratio rejects. `_similar_pairs`
    owns same-name pairs and `_duplicate_groups` owns identical bodies, so both are
    skipped here. A function never pairs with a function nested in it, because the
    body of the outer function holds the inner one.
    """

    candidates = sorted(
        (
            function
            for function in functions
            if function.statement_count >= 2
            and len(function.body_tokens) >= thresholds.min_tokens
        ),
        key=lambda function: (len(function.body_tokens), *_function_location(function)),
    )
    token_views = [_token_views(function, renamed) for function in candidates]
    pairs: list[SimilarFunctionPair] = []
    for index, left in enumerate(candidates):
        for right_index in range(index + 1, len(candidates)):
            right = candidates[right_index]
            if len(left.body_tokens) / len(right.body_tokens) < thresholds.length_ratio:
                break
            if left.name == right.name or left.body_key == right.body_key:
                continue
            if _nested(left, right):
                continue
            scores = [
                score
                for left_view, right_view in zip(
                    token_views[index], token_views[right_index], strict=True
                )
                if (score := _view_score(left_view, right_view, thresholds)) is not None
            ]
            if scores:
                pairs.append(SimilarFunctionPair(score=max(scores), left=left, right=right))
    pairs.sort(
        key=lambda pair: (
            -pair.score,
            _function_location(pair.left),
            _function_location(pair.right),
        )
    )
    return tuple(pairs)


class _TokenView(NamedTuple):
    """Hold one token list of a body and its three-token shingles."""

    tokens: tuple[str, ...]
    shingles: frozenset[tuple[str, str, str]]


def _token_views(function: FunctionRecord, renamed: Renamer) -> tuple[_TokenView, _TokenView]:
    """Return the body tokens and the renamed tokens of one function, with their shingles."""

    renamed_tokens = renamed(function)
    return (
        _TokenView(function.body_tokens, _shingles(function.body_tokens)),
        _TokenView(renamed_tokens, _shingles(renamed_tokens)),
    )


def _view_score(
    left: _TokenView, right: _TokenView, thresholds: CrossNameThresholds
) -> float | None:
    """Return the ratio of two token views, or None when a check rejects them."""

    shared = len(left.shingles & right.shingles)
    union = len(left.shingles) + len(right.shingles) - shared
    if not union or shared / union < thresholds.shingle_jaccard:
        return None
    return _token_ratio(left.tokens, right.tokens, thresholds.similarity)


def _shingles(tokens: tuple[str, ...]) -> frozenset[tuple[str, str, str]]:
    """Return the three-token shingles of one body token list."""

    return frozenset(zip(tokens, tokens[1:], tokens[2:], strict=False))


def _token_ratio(left: Sequence[str], right: Sequence[str], threshold: float) -> float | None:
    """Return the ``SequenceMatcher`` ratio of two token lists, or None below ``threshold``.

    The cheap ``quick_ratio`` upper bound rejects most pairs before the full ``ratio``.
    """

    matcher = difflib.SequenceMatcher(None, left, right)
    if matcher.quick_ratio() < threshold:
        return None
    score = matcher.ratio()
    return score if score >= threshold else None


def _nested(left: FunctionRecord, right: FunctionRecord) -> bool:
    """Return whether one function is defined in the body of the other."""

    if left.path != right.path:
        return False
    outer, inner = (left, right) if left.line <= right.line else (right, left)
    return outer.line < inner.line and inner.end_line <= outer.end_line


def _module_metrics(
    parsed_modules: Sequence[_source_facts.ParsedModule],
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
    parsed_modules: Sequence[_source_facts.ParsedModule],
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


def _function_location(function: FunctionRecord) -> tuple[str, int, str]:
    """Return a stable sort key for one function record."""

    return str(function.path), function.line, function.name


def _function_display(function: FunctionRecord) -> str:
    """Render a function location for terminal output."""

    return f"{function.path}:{function.line}:{function.name}"


__all__ = [
    "CrossNameThresholds",
    "FunctionComparison",
    "FunctionRecord",
    "MaintainabilityReport",
    "ModuleMetric",
    "SimilarFunctionPair",
    "analyze_python_files",
    "compare_functions",
    "render_report",
]
