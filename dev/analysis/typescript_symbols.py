"""Index the TypeScript files of the configured projects.

``index_typescript`` runs ``typescript_facts.mjs`` with Node one time for all files, then
turns its facts into the symbol and reference records of ``code_index``.

Each file is a module. Its ID is its path without the extension, with dots for the slashes,
such as ``map.frontend.src.main`` for ``map/frontend/src/main.tsx``. Each top-level
declaration is a member ``module:name``, of the kind ``function``, ``class``, ``variable``,
or ``type``. Each method of a top-level class is a member ``module:Class.name`` of the kind
``method``. As in Python, a second declaration of one name adds ``@`` and its line, such as
the setter ``module:Class.size@28``, and its ``variant_of`` names the first. The ``bases`` of
a class are the class that it extends and the types that it implements: the symbol ID of
each that resolves, else its dotted name, such as ``MapLibre.IControl``.

An import names a file relative to the importing file, or through an alias in the ``paths``
of the ``tsconfig.json`` of the project. Its names resolve through the exports of that file,
also through re-exports. A name that a declaration, a method, or the module code uses is a
reference when it names a top-level declaration of the file or an import. A member of a
namespace import, such as ``math.double``, resolves to that export, and a member of a class,
such as ``Client.create``, to that method. ``this.name`` in a class resolves to its method.
Another member, such as ``client.value`` or ``this.cache.get``, is a ``?.name`` callee when
a method has that name, as an attribute of unknown type is in Python. ``import("./x")`` uses
the default export of its file. Each import statement is an ``import`` reference to its
module.

``typescript_functions`` gives the duplicate report the bodies of the functions and methods.

A configured entry file and a declaration file run when their host loads them. A host also
uses the exports of an entry file, as Vite uses the default export of its config.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import json
from pathlib import Path
import posixpath
import subprocess
from typing import Any

from dev.analysis.records import source_hash, unknown_attribute
from dev.analysis.settings import AnalysisConfig
from dev.tools.python_source_facts import FunctionRecord
from dev.tools.python_sources import tracked_source_paths

FACTS_SCRIPT = Path(__file__).with_name("typescript_facts.mjs")
_SUFFIXES = (".d.ts", ".tsx", ".ts")
_IMPORT_SUFFIXES = ("", ".ts", ".tsx", ".d.ts", "/index.ts", "/index.tsx")


@dataclass(frozen=True)
class TypeScriptIndex:
    """The TypeScript part of the code index.

    Attributes:
        symbols: Symbol records with the fields of the Python records.
        references: Resolved reference records.
        failures: Projects and files that could not be read or parsed, with the error.
        sources: The text of each indexed file, by path.
    """

    symbols: list[dict[str, Any]]
    references: list[dict[str, Any]]
    failures: list[dict[str, str]]
    sources: dict[str, str]


def index_typescript(root: Path, config: AnalysisConfig) -> TypeScriptIndex:
    """Index the tracked TypeScript files of the configured projects.

    Args:
        root: Repository root.
        config: Analysis settings with the TypeScript projects and entry files.

    Returns:
        The symbols, references, failures, and sources of the TypeScript files. A project
        without a readable ``tsconfig.json``, an entry file outside the projects, a missing
        Node, and a file that does not parse are failures.
    """

    failures: list[dict[str, str]] = []
    aliases = _project_files(root, config, failures)
    failures.extend(
        {"file": entry, "error": "the entry file is not in a TypeScript project"}
        for entry in config.typescript_entrypoints
        if entry not in aliases
    )
    facts = _facts(root, sorted(aliases), failures)
    sources = {file: (root / file).read_text(encoding="utf-8") for file in facts}
    resolver = _Resolver(facts, aliases)
    symbols: list[dict[str, Any]] = []
    references: list[dict[str, Any]] = []
    for file, record in facts.items():
        entry = file in config.typescript_entrypoints
        symbols.extend(_symbols(file, record, sources[file], config, entry, resolver))
        references.extend(resolver.references(file, entry))
    return TypeScriptIndex(symbols, references, failures, sources)


def typescript_functions(
    root: Path, files: Sequence[str]
) -> list[tuple[FunctionRecord, tuple[str, ...]]]:
    """Return the functions and methods with a body in TypeScript files.

    Each record has the place and the body facts that ``typescript_facts.mjs`` gives, which
    leave out format and comments. Its ``body_key`` is the hash of the body tree, and its
    ``body_tokens`` list the nodes of that tree. Its ``line`` and ``end_line`` are those of
    the symbol in the index. The renamed tokens number the variable names of the body.

    Args:
        root: Repository root.
        files: Repository-relative TypeScript paths, such as the files of the index.

    Returns:
        Pairs of a record and its renamed tokens, in file and line order.

    Raises:
        ValueError: If Node fails or a file does not parse.
    """

    failures: list[dict[str, str]] = []
    facts = _facts(root, list(files), failures)
    if failures:
        failed = ", ".join(f"{item['file']}: {item['error']}" for item in failures)
        raise ValueError(f"TypeScript files did not parse: {failed}")
    return [
        (
            FunctionRecord(
                path=Path(file),
                name=item["name"],
                line=item["start_line"],
                end_line=item["end_line"],
                body_key=body["key"],
                body_source=body["source"],
                body_tokens=tuple(body["tokens"]),
                statement_count=body["statements"],
                is_forwarder=False,
            ),
            tuple(body["renamed"]),
        )
        for file, record in facts.items()
        for item in record["declarations"]
        if (body := item["body"]) is not None
    ]


def module_id(file: str) -> str:
    """Return the module ID of a TypeScript file, such as ``map.frontend.src.main``."""

    stem = next((file[: -len(suffix)] for suffix in _SUFFIXES if file.endswith(suffix)), file)
    return stem.replace("/", ".")


def _project_files(
    root: Path, config: AnalysisConfig, failures: list[dict[str, str]]
) -> dict[str, list[tuple[str, str]]]:
    """Return each tracked file of the projects with the import aliases of its project.

    An alias is a pair of a specifier prefix and a repository path prefix, such as
    ``("@/", "map/frontend/src/")`` for ``"@/*": ["./src/*"]``.
    """

    tracked = sorted(
        path.relative_to(root).as_posix()
        for pattern in ("*.ts", "*.tsx")
        for path in tracked_source_paths(root, pattern, include_tests=True)
    )
    files: dict[str, list[tuple[str, str]]] = {}
    for project in config.typescript_projects:
        settings = root / project / "tsconfig.json"
        try:
            tsconfig = json.loads(settings.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            failures.append({"file": f"{project}/tsconfig.json", "error": str(error)})
            continue
        options = tsconfig.get("compilerOptions", {})
        base = posixpath.normpath(posixpath.join(project, options.get("baseUrl", ".")))
        aliases = [
            (pattern.removesuffix("*"), posixpath.join(base, targets[0]).removesuffix("*"))
            for pattern, targets in options.get("paths", {}).items()
            if targets
        ]
        folders = [
            posixpath.normpath(posixpath.join(project, item)) for item in tsconfig["include"]
        ]
        for file in tracked:
            if any(file == folder or file.startswith(f"{folder}/") for folder in folders):
                files[file] = aliases
    return files


def _facts(
    root: Path, files: list[str], failures: list[dict[str, str]]
) -> dict[str, dict[str, Any]]:
    """Run the facts script for all files, and keep the facts of each file that parsed."""

    if not files:
        return {}
    try:
        result = subprocess.run(
            ["node", str(FACTS_SCRIPT), str(root)],
            input=json.dumps(files),
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        lines = (getattr(error, "stderr", None) or "").strip().splitlines() or [str(error)]
        failures.append({"file": FACTS_SCRIPT.name, "error": lines[-1]})
        return {}
    facts: dict[str, dict[str, Any]] = {}
    for record in json.loads(result.stdout):
        if record["error"]:
            failures.append({"file": record["file"], "error": record["error"]})
        else:
            facts[record["file"]] = record
    return facts


def _symbols(
    file: str,
    record: dict[str, Any],
    text: str,
    config: AnalysisConfig,
    entry: bool,
    resolver: _Resolver,
) -> list[dict[str, Any]]:
    """Return the module record and the declaration records of one file.

    The records have the fields of the Python records. The fields for Python only, such as
    ``decorators`` and ``main_guard``, are empty or false.
    """

    module = module_id(file)
    lines = text.splitlines()
    top = {
        "kind": "module",
        "name": module.rsplit(".", 1)[-1],
        "start_line": 1,
        "end_line": max(len(lines), 1),
        "signature": "",
        "docstring": record["docstring"],
        "code_hash": record["code_hash"],
    }
    rows: list[dict[str, Any]] = []
    for item in [top, *record["declarations"]]:
        member = item is not top
        owner = item.get("parent")
        variant_of = item.get("variant_of")
        rows.append(
            {
                "symbol_id": f"{module}:{item['id']}" if member else module,
                "language": "typescript",
                "kind": item["kind"],
                "name": item["name"],
                "module": module,
                "qualname": item["qualname"] if member else "",
                "parent": (f"{module}:{owner}" if owner else module) if member else None,
                "file": file,
                "start_line": item["start_line"],
                "end_line": item["end_line"],
                "signature": item["signature"],
                "docstring": item["docstring"],
                "decorators": [],
                "bases": [resolver.base(file, name) for name in item.get("bases", [])],
                "test": config.is_test(file),
                "main_guard": False,
                "runs_on_import": not member and (entry or file.endswith(".d.ts")),
                "aliases": {},
                "star_imports": [],
                "variant_of": f"{module}:{variant_of}" if variant_of else None,
                "code_hash": item["code_hash"],
                "source_hash": source_hash(lines[item["start_line"] - 1 : item["end_line"]]),
            }
        )
    return rows


class _Resolver:
    """Resolve the imports, exports, and name uses of the files of one index."""

    def __init__(
        self, facts: dict[str, dict[str, Any]], aliases: dict[str, list[tuple[str, str]]]
    ) -> None:
        self.facts = facts
        self.aliases = aliases
        self.declared = {
            file: {item["name"] for item in record["declarations"] if not item["parent"]}
            for file, record in facts.items()
        }
        # The class of each class and method ID, for ``this`` in their code.
        self.classes = {
            file: {
                item["id"]: item["parent"] or item["id"]
                for item in record["declarations"]
                if item["kind"] in ("class", "method")
            }
            for file, record in facts.items()
        }
        methods = [
            (file, item)
            for file, record in facts.items()
            for item in record["declarations"]
            if item["kind"] == "method"
        ]
        self.methods = {f"{module_id(file)}:{item['id']}" for file, item in methods}
        self.method_names = {item["name"] for _, item in methods}
        self.imports = {
            file: {item["local"]: item for item in record["imports"] if item["local"]}
            for file, record in facts.items()
        }

    def references(self, file: str, entry: bool) -> list[dict[str, Any]]:
        """Return the reference records of one file, one for each caller, callee, and line."""

        module = module_id(file)
        record = self.facts[file]
        found: dict[tuple[str, str, str, int], None] = {}

        def caller(item: dict[str, Any]) -> str:
            return f"{module}:{item['caller']}" if item["caller"] else module

        for item in record["imports"]:
            target = self.target_file(item["source"], file)
            if target is not None:
                found[(module, module_id(target), "import", item["line"])] = None
        for use in record["uses"]:
            for symbol_id, kind in self.used(file, use):
                found[(caller(use), symbol_id, kind, use["line"])] = None
        for item in record["dynamic"]:
            target = self.target_file(item["source"], file)
            if target is not None:
                found[(caller(item), module_id(target), "import", item["line"])] = None
                callee = self.exported(target, "default", set())
                if callee is not None:
                    found[(caller(item), callee, "call", item["line"])] = None
        if entry:
            for item in record["exports"]:
                callee = self.local(file, item["local"], set()) if "local" in item else None
                if callee is not None:
                    found[(module, callee, "read", 1)] = None
        return [
            {"caller": caller, "callee": callee, "kind": kind, "file": file, "line": line}
            for caller, callee, kind, line in found
        ]

    def target_file(self, specifier: str, file: str) -> str | None:
        """Return the indexed file that an import specifier names, or ``None`` outside."""

        if specifier.startswith("."):
            base = posixpath.join(posixpath.dirname(file), specifier)
        else:
            base = next(
                (
                    target + specifier[len(prefix) :]
                    for prefix, target in self.aliases.get(file, [])
                    if specifier.startswith(prefix)
                ),
                "",
            )
        if not base:
            return None
        base = posixpath.normpath(base)
        return next(
            (base + suffix for suffix in _IMPORT_SUFFIXES if base + suffix in self.facts), None
        )

    def used(self, file: str, use: dict[str, Any]) -> list[tuple[str, str]]:
        """Return the callees and kinds of one use in the code of a file.

        The member of a namespace import, such as ``math.double``, names that export, and
        the member of a class or of ``this`` in a class names its method. Another member is
        a ``?.name`` callee when a method has that name. A name of our code keeps the kind
        of the use. A member of an import from outside the indexed files names nothing.
        """

        name, member, kind = use["name"], use["member"], use["kind"]
        if name == "this":
            owner = self.classes[file].get(use["caller"])
            method = f"{module_id(file)}:{owner}.{member}"
            return [(method, kind)] if owner and method in self.methods else self.unknown(use)
        if name is None:
            return self.unknown(use)
        item = self.imports[file].get(name)
        if member is not None and item is not None and item["imported"] == "*":
            target = self.target_file(item["source"], file)
            if target is None:
                return []
            return [(self.exported(target, member, set()) or module_id(target), kind)]
        callee = self.local(file, name, set())
        if callee is None:
            return self.unknown(use) if item is None else []
        method = f"{callee}.{member}"
        if member is not None and method in self.methods:
            return [(method, kind)]
        return [(callee, kind), *self.unknown(use)]

    def unknown(self, use: dict[str, Any]) -> list[tuple[str, str]]:
        """Return the ``?.name`` callee of a member when a method has that name."""

        member = use["member"]
        if member is None or member not in self.method_names:
            return []
        return [(unknown_attribute(member), use["kind"])]

    def base(self, file: str, name: str) -> str:
        """Return the symbol ID of a base of a class, or its dotted name when it is outside.

        A dotted name resolves only through a namespace import, such as ``shapes.Base``.
        """

        head, _, rest = name.partition(".")
        if not rest:
            return self.local(file, name, set()) or name
        item = self.imports[file].get(head)
        target = (
            self.target_file(item["source"], file)
            if item is not None and item["imported"] == "*"
            else None
        )
        return (self.exported(target, rest, set()) if target is not None else None) or name

    def imported(
        self, file: str, item: dict[str, Any], seen: set[tuple[str, str]]
    ) -> str | None:
        """Return the symbol or module that one import of a file names."""

        target = self.target_file(item["source"], file)
        if target is None:
            return None
        if item["imported"] == "*":
            return module_id(target)
        return self.exported(target, item["imported"], seen)

    def local(self, file: str, name: str, seen: set[tuple[str, str]]) -> str | None:
        """Return the symbol of a top-level name of a file, declared there or imported."""

        if name in self.declared[file]:
            return f"{module_id(file)}:{name}"
        item = self.imports[file].get(name)
        return self.imported(file, item, seen) if item is not None else None

    def exported(self, file: str, name: str, seen: set[tuple[str, str]]) -> str | None:
        """Return the symbol that a file exports as ``name``, through each re-export."""

        if (file, name) in seen:
            return None
        seen.add((file, name))
        exports = self.facts[file]["exports"]
        for item in exports:
            if item["exported"] != name:
                continue
            if "local" in item:
                return self.local(file, item["local"], seen)
            target = self.target_file(item["source"], file)
            if target is None:
                return None
            if "imported" not in item:
                return module_id(target)
            return self.exported(target, item["imported"], seen)
        for item in exports:
            if item["exported"] == "*":
                target = self.target_file(item["source"], file)
                found = self.exported(target, name, seen) if target is not None else None
                if found is not None:
                    return found
        return None
