"""Group the functions of the code index that have equal or near-equal bodies.

Run ``python3 -m dev.analysis.code_index`` first, then ``python3 -m dev.analysis.duplicates``.
The command writes ``duplicates.jsonl`` to the output folder and prints the counts. The
``[duplicates]`` settings set the limits and can add the test files.

``compare_functions`` of ``dev.tools.python_maintainability`` finds three kinds of links
between two functions of one language:

- ``exact``: the bodies are equal without their docstrings, comments, and format.
- ``same-name``: the functions have one name and near-equal bodies.
- ``cross-name``: the functions have other names and near-equal bodies. Stricter limits
  apply.

The report compares the tracked Python files, then the functions and methods of the
TypeScript files of the index, which ``typescript_facts.mjs`` reads without format and
comments. A Python function never links to a TypeScript function. A body of one statement
is left out. A function never links to a function nested in it,
because the body of the outer function holds the inner one. A group is a connected set of
links, so a chain of near pairs can join two members that are not near. Each record holds:

- ``group_id``: ``dup-`` and a hash of the sorted member symbol IDs. It stays when a member
  moves in its file. It changes when a member joins or leaves the group, or moves to another
  module.
- ``kind``: ``exact`` when all members have one body, else ``similar``.
- ``size``: the number of members.
- ``score``: the score of the weakest link.
- ``members``: the ``symbol_id``, ``file``, ``start_line``, and ``end_line`` of each member
  from the index, the ``body_hash`` of its body without docstrings and comments, and its
  number of ``tokens``. A TypeScript token is a node of the body tree.
- ``pairs``: the links, each with ``left``, ``right``, ``score``, and ``match``.

A group is a candidate to review, not code to merge.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
import functools
import hashlib
from pathlib import Path
from typing import Any

from dev.analysis.records import ROOT, parse_command, read_jsonl, read_manifest, write_jsonl
from dev.analysis.settings import AnalysisConfig
from dev.analysis.typescript_symbols import typescript_functions
from dev.tools.python_maintainability import (
    FunctionComparison,
    FunctionRecord,
    compare_functions,
)
from dev.tools.python_source_facts import parse_modules
from dev.tools.python_sources import tracked_python_paths


def find_duplicates(
    root: Path, config: AnalysisConfig, symbols: Iterable[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Return the duplicate groups of one repository, joined to its code index.

    Args:
        root: Repository root.
        config: Analysis settings.
        symbols: Symbol records of ``code_index`` for the same source.

    Returns:
        One record for each group, the largest group first, then in file and line order.

    Raises:
        ValueError: If a file does not parse, or if a function of a group is not in the
            index, which then describes older source.
    """

    settings = config.duplicates
    symbols = list(symbols)

    def included(file: str) -> bool:
        return settings.include_tests or not config.is_test(file)

    paths = [
        path
        for path in tracked_python_paths(root, include_tests=True)
        if included(path.relative_to(root).as_posix())
    ]
    modules, failures = parse_modules(root, paths)
    if failures:
        failed = ", ".join(
            f"{path}: {error}"
            for path, error in sorted(failures, key=lambda item: str(item[0]))
        )
        raise ValueError(f"Python files did not parse: {failed}")
    compare = functools.partial(
        compare_functions,
        similarity_threshold=settings.similarity,
        similarity_length_ratio=settings.length_ratio,
        cross_name=settings.cross_name,
    )
    links = _links(compare([function for module in modules for function in module.functions]))
    typescript = sorted(
        row["file"]
        for row in symbols
        if row["language"] == "typescript"
        and row["kind"] == "module"
        and included(row["file"])
    )
    if typescript:
        renamed = dict(typescript_functions(root, typescript))
        links.extend(_links(compare(list(renamed), renamed=renamed.__getitem__)))
    return _Groups(symbols).records(links)


def main(argv: Sequence[str] | None = None) -> int:
    """Write ``duplicates.jsonl`` from the code index and the source, and print the counts.

    Args:
        argv: Command-line arguments. ``--config`` selects the settings file and
            ``--output`` replaces its output folder.

    Returns:
        0 after the report is written.
    """

    config, output, _ = parse_command(argv, __doc__.split("\n", 1)[0])
    read_manifest(output)
    groups = find_duplicates(ROOT, config, read_jsonl(output / "symbols.jsonl"))
    write_jsonl(output / "duplicates.jsonl", groups)
    exact = sum(group["kind"] == "exact" for group in groups)
    functions = sum(group["size"] for group in groups)
    print(
        f"{len(groups)} duplicate groups of {functions} functions in "
        f"{output / 'duplicates.jsonl'}: {exact} exact, {len(groups) - exact} similar"
    )
    return 0


_Link = tuple[FunctionRecord, FunctionRecord, float, str]


def _links(comparison: FunctionComparison) -> list[_Link]:
    """Return the links of a comparison, with each exact group as links to its first member."""

    links: list[_Link] = []
    for group in comparison.duplicate_groups:
        links.extend((group[0], other, 1.0, "exact") for other in group[1:])
    links.extend(
        (pair.left, pair.right, pair.score, "same-name") for pair in comparison.similar_pairs
    )
    links.extend(
        (pair.left, pair.right, pair.score, "cross-name")
        for pair in comparison.cross_name_pairs
    )
    return links


class _Groups:
    """Join the functions of the links to the index and build the group records."""

    def __init__(self, symbols: Iterable[Mapping[str, Any]]) -> None:
        self.by_name: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
        for row in symbols:
            if row["kind"] in ("function", "method"):
                self.by_name[row["file"], row["name"]].append(row)
        self.members: dict[str, dict[str, Any]] = {}
        self.parent: dict[str, str] = {}

    def records(self, links: Sequence[_Link]) -> list[dict[str, Any]]:
        """Return one record for each connected group of the links."""

        pairs: dict[str, list[dict[str, Any]]] = defaultdict(list)
        id_links = [
            (self._member(left), self._member(right), score, match)
            for left, right, score, match in links
        ]
        for left, right, _, _ in id_links:
            self.parent[self._root(left)] = self._root(right)
        for left, right, score, match in id_links:
            pairs[self._root(left)].append(
                {"left": left, "right": right, "score": round(score, 3), "match": match}
            )
        groups = [self._record(group_pairs) for group_pairs in pairs.values()]
        return sorted(
            groups,
            key=lambda group: (
                -group["size"],
                group["members"][0]["file"],
                group["members"][0]["start_line"],
            ),
        )

    def _member(self, function: FunctionRecord) -> str:
        """Return the symbol ID of one function, and keep its member record."""

        file = function.path.as_posix()
        matches = [
            row
            for row in self.by_name.get((file, function.name), ())
            if row["start_line"] <= function.line and row["end_line"] == function.end_line
        ]
        if not matches:
            raise ValueError(
                f"{file}:{function.line}: {function.name} is not in the code index. "
                "Run python3 -m dev.analysis.code_index again."
            )
        row = max(matches, key=lambda item: item["start_line"])
        symbol_id: str = row["symbol_id"]
        self.members[symbol_id] = {
            "symbol_id": symbol_id,
            "file": file,
            "start_line": row["start_line"],
            "end_line": row["end_line"],
            "body_hash": hashlib.sha256(function.body_key.encode("utf-8")).hexdigest()[:16],
            "tokens": len(function.body_tokens),
        }
        return symbol_id

    def _root(self, symbol_id: str) -> str:
        """Return the representative of the group of one symbol."""

        self.parent.setdefault(symbol_id, symbol_id)
        while self.parent[symbol_id] != symbol_id:
            self.parent[symbol_id] = self.parent[self.parent[symbol_id]]
            symbol_id = self.parent[symbol_id]
        return symbol_id

    def _record(self, pairs: list[dict[str, Any]]) -> dict[str, Any]:
        """Build the record of one group from its pairs."""

        ids = sorted({pair[side] for pair in pairs for side in ("left", "right")})
        members = sorted(
            (self.members[symbol_id] for symbol_id in ids),
            key=lambda member: (member["file"], member["start_line"]),
        )
        exact = len({member["body_hash"] for member in members}) == 1
        return {
            "group_id": "dup-"
            + hashlib.sha256("\n".join(ids).encode("utf-8")).hexdigest()[:12],
            "kind": "exact" if exact else "similar",
            "size": len(members),
            "score": min(pair["score"] for pair in pairs),
            "members": members,
            "pairs": sorted(
                pairs, key=lambda pair: (-pair["score"], pair["left"], pair["right"])
            ),
        }


__all__ = ["find_duplicates", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
