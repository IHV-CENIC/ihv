"""Resolve the names that code and text use to the symbols of the code index.

A symbol ID is a module name, such as ``pkg.mod``, or a module name and a qualified name,
such as ``pkg.mod:Class.method``. A reference names its target as a candidate:

- a dotted name, such as ``pkg.mod.func``, which the table resolves through modules,
  re-exports, star imports, and class members, also through the bases of a class. A name
  whose first part is a sibling module of the importing module, such as ``helpers.func``
  in ``pkg/cli.py`` with ``pkg/helpers.py``, resolves to that sibling, because a script
  that runs from its folder imports its siblings that way. In a text file, such a name
  resolves from the folder of the file, then from each folder above it, nearest first,
  because a container or a script often runs from the folder of its code. This folder match
  counts only when each part of the name resolves, because a file name such as
  ``dagster.yaml`` or ``run.sh`` also looks like a dotted name. A name that starts with a
  tracked symlink to a folder resolves in that folder, as Python imports through the link.
  A path through such a link names the file in that folder too.
- a symbol ID with more attributes, such as ``pkg.mod:Class.attr``
- a path that ends in ``.py`` or ``.sh``, which names the module of a tracked file. The
  ID of a shell module is its path, such as ``k8s/jobs/run.sh``. A relative path names the
  file beside the code or text that holds it, when that file exists. Else the longest
  tracked suffix of the path decides, and a bare file name must name one module.
- ``?.name``, an attribute of an object of unknown type, which can be any symbol with that name
- ``<type>?.<attributes>``, such as ``pkg.mod.Box?.size``, the attributes of a value whose
  annotation names a type, such as the parameter ``box: Box``. When the type resolves to one
  of our classes, the attributes resolve through it and its bases. Any other type, such as
  ``typing.Any`` or ``pathlib.Path``, tells nothing, so each attribute is ``?.name``. A
  ``Protocol`` adds ``?.name`` as well, because a class with the method does not need to
  inherit from the protocol. A test fake often has the methods of our class without its
  base, so the attributes of our class also reach each symbol of the test suite with that
  name.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path
import posixpath
import re
from typing import Any

from dev.analysis.records import attribute_name, text_file, unknown_attribute
from dev.tools.python_source_facts import package_parts

# A chain of re-exports longer than this is a cycle.
_MAX_ALIAS_DEPTH = 12

_TYPED = "?."
_FROM_IMPORT = re.compile(r"\bfrom\s+([A-Za-z_][\w.]*)\s+import\s+\(?([\w\s,]+)")
_TARGET = re.compile(r"(?<![\w.:])([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*):([A-Za-z_]\w*(?:\.\w+)*)")
_DOTTED = re.compile(r"(?<![\w.])[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+")
_PATH = re.compile(r"[\w./-]*\w\.(?:py|sh)\b")


def text_candidates(text: str) -> set[str]:
    """Return the module names, symbol targets, and script paths that ``text`` names.

    Args:
        text: Any text, such as a shell command, a YAML value, or a Python string literal.

    Returns:
        Dotted names, such as ``pkg.mod`` and ``pkg.mod.name`` from ``from pkg.mod import
        name`` or ``pkg.mod:name``, and paths that end in ``.py`` or ``.sh``. The table
        drops each candidate that names nothing in the repository.
    """

    candidates: set[str] = set()
    for match in _FROM_IMPORT.finditer(text):
        module = match[1]
        candidates.add(module)
        for part in match[2].split(","):
            words = part.split()
            if words:
                candidates.add(f"{module}.{words[0]}")
    candidates.update(f"{match[1]}.{match[2]}" for match in _TARGET.finditer(text))
    candidates.update(
        name for name in _DOTTED.findall(text) if not name.endswith((".py", ".sh"))
    )
    candidates.update(_PATH.findall(text))
    return candidates


def typed_attribute(type_candidate: str, attributes: list[str]) -> str:
    """Return the candidate of the attributes of a value of a type, ``<type>?.<attributes>``.

    Args:
        type_candidate: The candidate of the type, such as ``pkg.mod.Box``.
        attributes: The attribute chain after the value, such as ``["size"]``.

    Returns:
        The candidate, such as ``pkg.mod.Box?.size``.
    """

    return f"{type_candidate}{_TYPED}{'.'.join(attributes)}"


class SymbolTable:
    """Resolve reference candidates against the symbol records of one code index.

    Args:
        symbols: Symbol records. A module record holds its ``aliases``, which map each name
            that module-level imports bind to the dotted names they import, and its
            ``star_imports``. A class record holds the candidates of its ``bases``.
        links: The path of each tracked symlink to a folder, and the path of that folder,
            such as ``vision/label_studio`` and ``vision/label-studio/tools``.
    """

    def __init__(
        self, symbols: Iterable[Mapping[str, Any]], links: Mapping[str, str] | None = None
    ) -> None:
        self._links = {
            tuple(link.split("/")): target.split("/") for link, target in (links or {}).items()
        }
        self._longest_link = max(map(len, self._links), default=0)
        self._kinds: dict[str, str] = {}
        self._aliases: dict[str, Mapping[str, list[str]]] = {}
        self._packages: dict[str, list[str]] = {}
        self._files: dict[str, str] = {}
        self._module_files: dict[str, str] = {}
        self._stars: dict[str, list[str]] = {}
        self._raw_bases: dict[str, list[str]] = {}
        self._bases: dict[str, list[str]] = {}
        self._paths: dict[str, list[str]] = defaultdict(list)
        self.names: dict[str, list[str]] = defaultdict(list)
        self._test_names: dict[str, list[str]] = defaultdict(list)
        for row in symbols:
            symbol_id = row["symbol_id"]
            self._kinds[symbol_id] = row["kind"]
            if row["kind"] == "module":
                self._aliases[symbol_id] = row["aliases"]
                self._stars[symbol_id] = row["star_imports"]
                self._packages[symbol_id] = package_parts(Path(row["file"]))
                self._files[row["file"]] = symbol_id
                self._module_files[symbol_id] = row["file"]
                parts = row["file"].split("/")
                for start in range(len(parts)):
                    self._paths["/".join(parts[start:])].append(symbol_id)
            else:
                self.names[row["name"]].append(symbol_id)
                if row["test"]:
                    self._test_names[row["name"]].append(symbol_id)
            if row["kind"] == "class":
                self._raw_bases[symbol_id] = row["bases"]
        self._top_names = {
            symbol_id.split(".")[0]
            for symbol_id, kind in self._kinds.items()
            if kind == "module"
        }

    def resolved_bases(self, class_id: str) -> list[str]:
        """Return each base of a class as its class ID, or as its candidate when outside.

        A base outside the repository keeps its candidate, such as ``ast.NodeVisitor``.
        """

        if class_id not in self._bases:
            self._bases[class_id] = []
            for candidate in self._raw_bases.get(class_id, []):
                found, rest = self.resolve(candidate, importer=class_id)
                is_class = found is not None and not rest and self._kinds[found] == "class"
                self._bases[class_id].append(found if is_class and found else candidate)
        return self._bases[class_id]

    def resolve(
        self, candidate: str, *, importer: str | None = None
    ) -> tuple[str | None, tuple[str, ...]]:
        """Resolve a dotted name or a symbol ID with attributes to the deepest symbol.

        Args:
            candidate: A dotted name, such as ``pkg.mod.Class.attr``, or a symbol ID with
                attributes, such as ``pkg.mod:Class.attr``.
            importer: The symbol ID whose code names the candidate, or ``text:<path>``
                for a text file. Its sibling modules resolve, as the module docstring
                describes.

        Returns:
            The ID of the deepest symbol that the name reaches, and the attributes after it
            that the table could not resolve. The ID is ``None`` when the name starts outside
            the repository.
        """

        text = importer is not None and text_file(importer) is not None
        return self._resolve(candidate, 0, self._prefixes(importer), whole_folder_match=text)

    def targets(
        self, candidate: str, kind: str, *, importer: str | None = None
    ) -> list[tuple[str, str]]:
        """Return the callee IDs and kinds that one reference candidate gives.

        Args:
            candidate: A reference candidate, as the module docstring describes.
            kind: The reference kind, such as ``call``, ``read``, ``import``, or ``text``.
            importer: The symbol ID whose code holds the candidate, as for ``resolve``.

        Returns:
            Pairs of a callee and a kind. A resolved symbol keeps ``kind``. Attributes that
            the table cannot resolve become ``?.name`` callees, and only names that some
            symbol has stay. An ``import`` keeps only a module target, because importing a
            name does not run it. A candidate outside the repository gives nothing.
        """

        name = attribute_name(candidate)
        if name is not None:
            return [(candidate, kind)] if name in self.names else []
        type_candidate, typed, chain = candidate.partition(_TYPED)
        if typed:
            return self._typed_targets(type_candidate, chain.split("."), kind, importer)
        if candidate.endswith((".py", ".sh")):
            return [(module, kind) for module in self._modules_for_path(candidate, importer)]
        found, rest = self.resolve(candidate, importer=importer)
        if found is None:
            return []
        if kind == "import":
            return [(found, kind)] if not rest and self._kinds[found] == "module" else []
        pairs = [(found, "read" if rest else kind)]
        for index, attribute in enumerate(rest):
            if attribute in self.names:
                pairs.append(
                    (unknown_attribute(attribute), kind if index == len(rest) - 1 else "read")
                )
        return pairs

    def _typed_targets(
        self, type_candidate: str, attributes: list[str], kind: str, importer: str | None
    ) -> list[tuple[str, str]]:
        """Return the targets of the attributes of a value of a type, as the docstring says."""

        kinds = [
            kind if index == len(attributes) - 1 else "read"
            for index in range(len(attributes))
        ]
        unknown = [
            (unknown_attribute(attribute), attribute_kind)
            for attribute, attribute_kind in zip(attributes, kinds, strict=True)
            if attribute in self.names
        ]
        found, rest = self.resolve(type_candidate, importer=importer)
        if found is None or rest or self._kinds[found] != "class":
            return unknown
        pairs = self.targets(".".join([found, *attributes]), kind)
        if self._is_protocol(found):
            extra = unknown
        else:
            # An attribute that stays ``?.name`` already reaches the test suite.
            covered = {attribute_name(callee) for callee, _ in pairs}
            extra = [
                (symbol_id, attribute_kind)
                for attribute, attribute_kind in zip(attributes, kinds, strict=True)
                if attribute not in covered
                for symbol_id in self._test_names.get(attribute, [])
            ]
        pairs.extend(pair for pair in extra if pair not in pairs)
        return pairs

    def _is_protocol(self, class_id: str, seen: set[str] | None = None) -> bool:
        """Return whether a class or one of its repository bases has the base ``Protocol``."""

        seen = seen if seen is not None else set()
        for base in self.resolved_bases(class_id):
            if base in self._kinds:
                if base not in seen:
                    seen.add(base)
                    if self._is_protocol(base, seen):
                        return True
            elif base.rsplit(".", 1)[-1] == "Protocol":
                return True
        return False

    def _prefixes(self, importer: str | None) -> list[list[str]]:
        """Return the folders, as module name parts, where the siblings of an importer are.

        A module has the folder of its package. A text file has its own folder and each
        folder above it, nearest first. The top folder is not a prefix, because a name
        there is a top-level name.
        """

        if importer is None:
            return []
        path = text_file(importer)
        if path is not None:
            folders = posixpath.dirname(path).split("/")
            return [folders[:end] for end in range(len(folders), 0, -1) if folders[0]]
        package = self._packages.get(importer.partition(":")[0], [])
        return [package] if package else []

    def _file_of(self, importer: str | None) -> str | None:
        """Return the path of the text file or module that holds an importer."""

        if importer is None:
            return None
        path = text_file(importer)
        if path is not None:
            return path
        return self._module_files.get(importer.partition(":")[0])

    def _resolve(
        self,
        candidate: str,
        depth: int,
        prefixes: list[list[str]],
        *,
        whole_folder_match: bool = False,
    ) -> tuple[str | None, tuple[str, ...]]:
        """Resolve one candidate, following at most ``_MAX_ALIAS_DEPTH`` re-exports.

        With ``whole_folder_match``, a name that resolves through a folder in ``prefixes``
        must resolve to its last part, as the module docstring describes for text files.
        """

        if depth > _MAX_ALIAS_DEPTH:
            return None, ()
        if ":" in candidate:
            module, _, qualname = candidate.partition(":")
            if self._kinds.get(module) != "module":
                return None, ()
            return self._member(module, qualname.split(".") if qualname else [], depth)
        parts = self._through_link(candidate.split("."))
        folder_match = parts[0] not in self._top_names
        if folder_match:
            prefix = next(
                (
                    prefix
                    for prefix in prefixes
                    if self._kinds.get(".".join([*prefix, parts[0]])) == "module"
                ),
                None,
            )
            if prefix is None:
                return None, ()
            parts = [*prefix, *parts]
        for end in range(len(parts), 0, -1):
            module = ".".join(parts[:end])
            if self._kinds.get(module) == "module":
                found, rest = self._member(module, parts[end:], depth)
                if folder_match and whole_folder_match and rest:
                    return None, ()
                return found, rest
        return None, ()

    def _through_link(self, parts: list[str]) -> list[str]:
        """Replace the longest linked folder at the start of a name or path with its target."""

        for end in range(min(len(parts), self._longest_link), 0, -1):
            target = self._links.get(tuple(parts[:end]))
            if target is not None:
                return [*target, *parts[end:]]
        return parts

    def _member(
        self, module: str, parts: list[str], depth: int
    ) -> tuple[str | None, tuple[str, ...]]:
        """Resolve the attributes of a module through its definitions and imports."""

        if not parts:
            return module, ()
        head, rest = parts[0], parts[1:]
        symbol_id = f"{module}:{head}"
        if symbol_id in self._kinds:
            return self._attributes(symbol_id, rest)
        aliases = self._aliases[module].get(head, [])
        for alias in aliases:
            found, left = self._resolve(
                ".".join([alias, *rest]), depth + 1, self._prefixes(module)
            )
            if found is not None:
                return found, left
        if aliases:
            return None, ()
        for star in self._stars[module]:
            found, left = self._resolve(
                ".".join([star, *parts]), depth + 1, self._prefixes(module)
            )
            if found is not None and found != star:
                return found, left
        return module, tuple(parts)

    def _attributes(self, symbol_id: str, rest: list[str]) -> tuple[str, tuple[str, ...]]:
        """Follow class members from one symbol for as long as each attribute resolves."""

        for index, attribute in enumerate(rest):
            member = self._class_member(symbol_id, attribute, set())
            if member is None:
                return symbol_id, tuple(rest[index:])
            symbol_id = member
        return symbol_id, ()

    def _class_member(self, symbol_id: str, attribute: str, seen: set[str]) -> str | None:
        """Find a member in a symbol, then in the repository bases of a class, depth first."""

        direct = f"{symbol_id}.{attribute}"
        if direct in self._kinds:
            return direct
        if self._kinds.get(symbol_id) != "class":
            return None
        for base in self.resolved_bases(symbol_id):
            if base in self._kinds and base not in seen:
                seen.add(base)
                found = self._class_member(base, attribute, seen)
                if found is not None:
                    return found
        return None

    def _modules_for_path(self, path: str, importer: str | None) -> list[str]:
        """Return the modules that a path names, as the module docstring describes."""

        near = self._file_of(importer)
        if near is not None and not path.startswith("/"):
            beside = posixpath.normpath(posixpath.join(posixpath.dirname(near), path))
            if beside in self._files:
                return [self._files[beside]]
        parts = self._through_link(
            [part for part in path.split("/") if part not in {"", ".", ".."}]
        )
        for start in range(len(parts) - 1):
            found = self._paths.get("/".join(parts[start:]))
            if found:
                return found
        found = self._paths.get(parts[-1], []) if parts else []
        return found if len(found) == 1 else []
