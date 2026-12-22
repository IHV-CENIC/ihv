"""Report the symbols of the code index that no entrypoint reaches.

Run ``python3 -m dev.analysis.code_index`` first, then ``python3 -m dev.analysis.orphans``.
The command writes ``orphans.jsonl`` to the output folder and prints the counts.

These are the entrypoints of production code:

- the modules with a ``__main__`` guard, the modules that do work on import, and the
  ``__main__.py`` files
- the shell scripts that Git keeps with the executable mode
- the modules and symbols that a configured text file names, or that a Python file of a
  dependent repository imports
- the configured ``modules`` and ``symbols``

These are the entrypoints of the test suite:

- the files that a test runner collects: pytest, Vitest, or ``make test`` for shell scripts
- the test files with a ``__main__`` guard or work on import, and the executable test scripts
- the text files of the test folders

Production code that only a test file reaches belongs to the test suite. This is also true
when a production text file, such as a CI file, names that test file.

A symbol is reachable from an entrypoint through references. These links are implicit:

- A member reaches its class or module, and a module reaches its package.
- Each definition of a name reaches the other definitions of that name in the same body,
  such as a property and its setter, because code that names one can run any of them. The
  members of two definitions of a class reach each other in the same way.
- A class reaches its ``__dunder__`` methods and its TypeScript ``constructor``, and its
  methods when it has a base outside the repository that is not inert, because that base
  can call them.
- A module or class reaches each member that a registration decorator registers, and each
  function or method whose name matches a configured hook, such as ``pytest_*`` or
  ``setup_method``.
- A method reaches each override in a subclass.
- A module that pytest collects reaches its test functions and test classes. A test class
  reaches its test methods, also those that it inherits from our classes. The settings hold
  the name patterns. A class with a configured test case base, such as
  ``unittest.TestCase``, is a test class.

Each record has a ``category``: ``unreachable`` when no entrypoint reaches the symbol, or
``test-only`` when only the entrypoints of the test suite reach production code. Each module
is its own record, so each file gets one review. Below a module, the report names only the
outermost symbol of each orphan tree and counts the ``members`` below it, and only the first
definition of a name. The ``confidence`` is ``high`` when no other tracked file names the
symbol, else ``medium``. The ``dead_callers`` are the unreachable symbols whose references
resolve to the symbol. A call through an object of unknown type, such as ``obj.name()``,
is not a dead caller, because it can call any symbol with that name. Such a call reaches
only the symbols of the language of its caller.
"""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Iterable, Sequence
from pathlib import PurePosixPath
from typing import Any

from dev.analysis.records import (
    attribute_name,
    parse_command,
    read_index,
    text_file,
    write_jsonl,
)
from dev.analysis.settings import AnalysisConfig, matches


def find_orphans(
    symbols: list[dict[str, Any]], references: list[dict[str, Any]], config: AnalysisConfig
) -> list[dict[str, Any]]:
    """Return the orphan records of one code index.

    Args:
        symbols: Symbol records of ``code_index``.
        references: Reference records of ``code_index``.
        config: Analysis settings.

    Returns:
        One record for the outermost symbol of each orphan tree, in file and line order.

    Raises:
        ValueError: If a configured entrypoint names no symbol of the index.
    """

    rows = {row["symbol_id"]: row for row in symbols}
    graph = _Graph(rows, references, config)
    production, tests = graph.roots()
    reach_production = graph.reach(production, production=True)
    reach_all = graph.reach(production | tests, production=False)
    categories: dict[str, str] = {}
    for symbol_id, row in rows.items():
        if symbol_id not in reach_all:
            categories[symbol_id] = "unreachable"
        elif symbol_id not in reach_production and not row["test"]:
            categories[symbol_id] = "test-only"
    orphans: list[dict[str, Any]] = []
    for symbol_id, category in categories.items():
        row = rows[symbol_id]
        if any(
            categories.get(owner) == category
            for owner in (row["parent"], row["variant_of"])
            if owner
        ):
            continue
        orphans.append(
            _orphan_record(
                row, category, graph.callers(symbol_id, reach_all), graph.member_counts
            )
        )
    return sorted(orphans, key=lambda item: (item["file"], item["start_line"]))


def main(argv: Sequence[str] | None = None) -> int:
    """Write ``orphans.jsonl`` from the code index and print the counts.

    Args:
        argv: Command-line arguments. ``--config`` selects the settings file and
            ``--output`` replaces its output folder.

    Returns:
        0 after the report is written.
    """

    config, output, _ = parse_command(argv, __doc__.split("\n", 1)[0])
    orphans = find_orphans(*read_index(output), config)
    write_jsonl(output / "orphans.jsonl", orphans)
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for orphan in orphans:
        counts[orphan["category"], orphan["confidence"]] += 1
    summary = ", ".join(
        f"{count} {category} {level}" for (category, level), count in sorted(counts.items())
    )
    print(f"{len(orphans)} orphans in {output / 'orphans.jsonl'}: {summary or 'none'}")
    return 0


class _Graph:
    """The reference graph of one index, with the implicit links of the module docstring."""

    def __init__(
        self,
        rows: dict[str, dict[str, Any]],
        references: list[dict[str, Any]],
        config: AnalysisConfig,
    ) -> None:
        self.rows = rows
        self.config = config
        self.edges: dict[str, set[str]] = defaultdict(set)
        self.reverse: dict[str, set[str]] = defaultdict(set)
        # The symbols of each name, and of each language and name.
        self.names: dict[str, list[str]] = defaultdict(list)
        self.language_names: dict[tuple[str, str], list[str]] = defaultdict(list)
        self.children: dict[str, list[str]] = defaultdict(list)
        self.text_files: dict[str, str] = {}
        for symbol_id, row in rows.items():
            if row["kind"] != "module":
                self.names[row["name"]].append(symbol_id)
                self.language_names[row["language"], row["name"]].append(symbol_id)
                self.children[row["parent"]].append(symbol_id)
        for reference in references:
            caller, callee = reference["caller"], reference["callee"]
            self.edges[caller].add(callee)
            self.reverse[callee].add(caller)
            path = text_file(caller)
            if path is not None:
                self.text_files[caller] = path
        self.member_counts = {symbol_id: self._count_members(symbol_id) for symbol_id in rows}
        self._link_implicit()

    def package(self, symbol_id: str) -> str | None:
        """Return the package module of a module, when the index has one."""

        if self.rows[symbol_id]["kind"] != "module" or "." not in symbol_id:
            return None
        package = symbol_id.rsplit(".", 1)[0]
        return package if package in self.rows else None

    def roots(self) -> tuple[set[str], set[str]]:
        """Return the entrypoints of production code and of the test suite."""

        production: set[str] = set()
        tests: set[str] = set()
        for symbol_id, row in self.rows.items():
            if row["kind"] != "module":
                continue
            if row["test"]:
                if (
                    self.config.is_test_entry(row["file"])
                    or row["main_guard"]
                    or row["runs_on_import"]
                ):
                    tests.add(symbol_id)
            elif (
                row["main_guard"]
                or row["runs_on_import"]
                or PurePosixPath(row["file"]).name == "__main__.py"
            ):
                production.add(symbol_id)
        for caller, path in self.text_files.items():
            (tests if self.config.is_test(path) else production).add(caller)
        configured = {*self.config.entry_modules, *self.config.entry_symbols}
        unknown = sorted(configured - self.rows.keys())
        if unknown:
            raise ValueError(f"configured entrypoints name no symbol: {', '.join(unknown)}")
        return production | configured, tests

    def reach(self, starts: Iterable[str], *, production: bool) -> set[str]:
        """Return the symbols that the start nodes reach.

        A ``?.name`` callee reaches each symbol with that name in the language of the
        caller, or in each language for a text file. With ``production``, the search does
        not enter the symbols of test files.
        """

        seen = set(starts)
        queue = deque(seen)
        while queue:
            caller = queue.popleft()
            language = self.rows.get(caller, {}).get("language")
            for callee in self.edges.get(caller, ()):
                name = attribute_name(callee)
                if name is None:
                    targets = [callee]
                elif language is None:
                    targets = self.names.get(name, [])
                else:
                    targets = self.language_names.get((language, name), [])
                for target in targets:
                    if production and self.rows.get(target, {}).get("test"):
                        continue
                    if target not in seen:
                        seen.add(target)
                        queue.append(target)
        return seen

    def callers(self, symbol_id: str, live: set[str]) -> list[str]:
        """Return the symbols outside ``live`` whose references resolve to a symbol."""

        return sorted(
            caller
            for caller in self.reverse.get(symbol_id, set())
            if caller not in live
            and caller != symbol_id
            and not caller.startswith((f"{symbol_id}.", f"{symbol_id}:"))
        )

    def _count_members(self, symbol_id: str) -> int:
        """Count the classes, functions, and methods below a symbol."""

        return sum(
            1 + self._count_members(child) for child in self.children.get(symbol_id, [])
        )

    def _link_implicit(self) -> None:
        """Add the implicit links that the module docstring lists."""

        for symbol_id, row in self.rows.items():
            parent = row["parent"] or self.package(symbol_id)
            if parent:
                self.edges[symbol_id].add(parent)
            first = self._first_definition(row)
            if first:
                self.edges[symbol_id].add(first)
                self.edges[first].add(symbol_id)
            if row["kind"] == "module":
                self._link_tests(symbol_id, row)
                continue
            name = row["name"]
            dunder = (name.startswith("__") and name.endswith("__")) or (
                row["kind"] == "method"
                and row["language"] == "typescript"
                and name == "constructor"
            )
            registered = any(
                matches(decorator, self.config.registration_decorators)
                for decorator in row["decorators"]
            )
            module_function = (
                row["kind"] == "function" and self.rows[row["parent"]]["kind"] == "module"
            )
            hook = (module_function and matches(name, self.config.hook_functions)) or (
                row["kind"] == "method" and matches(name, self.config.hook_methods)
            )
            if dunder or registered or hook:
                self.edges[row["parent"]].add(symbol_id)
            if row["kind"] == "class":
                self._link_class(symbol_id)

    def _first_definition(self, row: dict[str, Any]) -> str | None:
        """Return the ID of the first definition of a symbol that a body defines again.

        A member of a class that is defined again has the member of the same name in the
        first definition of that class, when that member exists.
        """

        if row["variant_of"]:
            return str(row["variant_of"])
        parent = self.rows.get(row["parent"] or "")
        if parent is None or parent["kind"] == "module":
            return None
        first_parent = self._first_definition(parent)
        twin = f"{first_parent}.{row['name']}"
        return twin if first_parent and twin in self.rows else None

    def _link_class(self, class_id: str) -> None:
        """Link a class to methods that its bases can call, and its bases to overrides."""

        methods = [
            child
            for child in self.children.get(class_id, [])
            if self.rows[child]["kind"] == "method"
        ]
        inside, outside = self._ancestors(class_id)
        if any(not matches(base, self.config.inert_bases) for base in outside):
            self.edges[class_id].update(methods)
        for base in inside:
            for method in methods:
                inherited = f"{base}.{self.rows[method]['name']}"
                if inherited in self.rows:
                    self.edges[inherited].add(method)

    def _link_tests(self, module_id: str, row: dict[str, Any]) -> None:
        """Link a module that pytest collects to its tests and hooks."""

        if not (row["test"] and self.config.is_test_entry(row["file"])):
            return
        config = self.config
        for child in self.children.get(module_id, []):
            name, kind = self.rows[child]["name"], self.rows[child]["kind"]
            if kind == "function" and matches(name, config.test_functions):
                self.edges[module_id].add(child)
            elif kind == "class" and (
                matches(name, config.test_classes)
                or any(
                    matches(base, config.test_case_bases) for base in self._ancestors(child)[1]
                )
            ):
                self.edges[module_id].add(child)
                self.edges[child].update(
                    method
                    for owner in [child, *self._ancestors(child)[0]]
                    for method in self.children.get(owner, [])
                    if matches(self.rows[method]["name"], config.test_functions)
                )

    def _ancestors(self, class_id: str) -> tuple[list[str], list[str]]:
        """Return the bases of a class, also the bases of its repository bases.

        Returns:
            The IDs of the repository classes that the class inherits from, and the last
            name part of each base outside the repository, such as ``TestCase``.
        """

        inside: list[str] = []
        outside: list[str] = []
        pending = [class_id]
        while pending:
            for base in self.rows[pending.pop()]["bases"]:
                if base not in self.rows:
                    outside.append(base.rsplit(".", 1)[-1])
                elif base not in inside and base != class_id:
                    inside.append(base)
                    pending.append(base)
        return inside, outside


def _orphan_record(
    row: dict[str, Any],
    category: str,
    dead_callers: list[str],
    member_counts: dict[str, int],
) -> dict[str, Any]:
    """Build the report record of one orphan."""

    if category == "test-only":
        reason = "only the test suite reaches it"
    elif dead_callers:
        reason = "only unreachable code refers to it"
    else:
        reason = "no resolved reference names it"
    return {
        "symbol_id": row["symbol_id"],
        "kind": row["kind"],
        "file": row["file"],
        "start_line": row["start_line"],
        "end_line": row["end_line"],
        "category": category,
        "confidence": "high" if row["mentions"] == 0 else "medium",
        "reason": reason,
        "mentions": row["mentions"],
        "members": member_counts[row["symbol_id"]],
        "dead_callers": dead_callers,
    }


if __name__ == "__main__":
    raise SystemExit(main())
