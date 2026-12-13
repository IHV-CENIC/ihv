"""Rewrite the references to moved files that only Python code makes.

These are imports, the names that imports bind, and paths built from ``Path(__file__)``. The
other references in a Python file, such as dotted names in strings and repository paths,
follow the rules for any text.
"""

from __future__ import annotations

import ast
import builtins
import io
import keyword
import posixpath
import re
import tokenize
import warnings
from collections import Counter
from dataclasses import dataclass

from dev.tools.move_paths.edits import Edits
from dev.tools.move_paths.plan import MovePlan

FILE_NOTE = "uses __file__; check paths that depend on folder depth"
_BUILTINS = frozenset(dir(builtins))
_FROM_MODULE = re.compile(r"from\s+([\w.]+)\s+import\b")
_STRING = r"(?:\"[^\"\\\n]*\"|'[^'\\\n]*')"
# A formatter can wrap the chain, so whitespace may come before each ``.``.
_FILE_PATH = re.compile(
    r"(?P<base>Path\(__file__\)(?:\s*\.(?:resolve|absolute)\(\))?)\s*"
    r"(?:\.parents\[(?P<index>\d+)\]|(?P<parent>\.parent(?![\w(])(?:\s*\.parent(?![\w(]))*)"
    rf"|\.with_name\(\s*(?P<name>{_STRING})\s*\))"
    rf"(?P<chain>(?:\s*/\s*{_STRING})*)"
)
_FOLLOWING_ACCESS = re.compile(r"\s*[.(\[]")
_QUOTED = re.compile(_STRING)
_OWN_FILE = re.compile(r"(?<![\w.])__file__\b")
_LAYOUT_TOKENS = {
    tokenize.NL,
    tokenize.NEWLINE,
    tokenize.COMMENT,
    tokenize.INDENT,
    tokenize.DEDENT,
}


def parse_python(text: str) -> ast.Module | None:
    """Parse Python source, or return ``None`` when it is not valid Python."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        try:
            return ast.parse(text)
        except (SyntaxError, ValueError):
            return None


class _Lines:
    """Turn AST and token positions into offsets in the text."""

    def __init__(self, text: str) -> None:
        self.lines = io.StringIO(text, newline="").readlines()
        self.starts = [0]
        for line in self.lines:
            self.starts.append(self.starts[-1] + len(line))

    def at_byte(self, lineno: int, col: int) -> int:
        """Return the offset of an AST position, whose column counts UTF-8 bytes."""
        line = self.lines[lineno - 1]
        return self.starts[lineno - 1] + len(line.encode()[:col].decode(errors="ignore"))

    def at_char(self, lineno: int, col: int) -> int:
        """Return the offset of a token position, whose column counts characters."""
        return self.starts[lineno - 1] + col


@dataclass(frozen=True)
class _Name:
    """One name in a ``from PACKAGE import`` statement, and where it goes.

    Attributes:
        alias: The imported name as the statement writes it.
        parent: The package to import from after the move.
        name: The name to import from that package.
        module: Whether the name is a moved module or package.
    """

    alias: ast.alias
    parent: str
    name: str
    module: bool

    @property
    def binds_old_name(self) -> bool:
        """Return whether the import binds a renamed module under the module's old name.

        ``old as old`` is an explicit re-export, so it keeps the old name.
        """
        return self.module and self.alias.asname is None and self.name != self.alias.name


def python_edits(
    text: str, path: str, plan: MovePlan, edits: Edits
) -> tuple[list[str], list[str]]:
    """Add the Python-only replacements for one file to ``edits``.

    Args:
        text: The file content.
        path: The repository-relative path of the file before the move.
        plan: The move plan.
        edits: The replacements for this file.

    Returns:
        The problems that block the move, and the notes for a person.
    """
    tree = parse_python(text)
    if tree is None:
        return [], []
    lines = _Lines(text)
    imports = [
        (node, _names(node, plan))
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and not node.level and node.module
    ]
    module_imports = [
        (node, item)
        for node in ast.walk(tree)
        if isinstance(node, ast.Import) and (item := _module_import(node, plan)) is not None
    ]
    items = [item for _, names in imports for item in names]
    items += [item for _, item in module_imports]
    rebound = {id(item.alias) for item in items if item.binds_old_name}
    rebound.update(id(node.names[0]) for node, _ in module_imports)
    renames, notes = _bound_names(text, tree, items, rebound, plan)
    problems = []
    for node, names in imports:
        problem = _import_from_edit(node, names, renames, lines, edits)
        if problem:
            problems.append(problem)
    for statement, item in module_imports:
        start = lines.at_byte(statement.lineno, statement.col_offset)
        end = lines.at_byte(
            statement.end_lineno or statement.lineno, statement.end_col_offset or 0
        )
        edits.add(start, end, f"from {item.parent} import {_alias_text(item, renames)}")
    notes += _import_edits(tree, plan, lines, edits)
    _rename_names(text, renames, lines, edits)
    if _file_path_edits(text, path, plan, edits):
        notes.append(FILE_NOTE)
    return problems, notes


def _names(node: ast.ImportFrom, plan: MovePlan) -> list[_Name]:
    """Return where each name of a ``from PACKAGE import`` statement goes."""
    module = node.module or ""
    names = []
    for alias in node.names:
        new = plan.modules.get(f"{module}.{alias.name}")
        if new is None:
            names.append(_Name(alias, plan.new_module(module), alias.name, False))
        else:
            parent, _, name = new.rpartition(".")
            names.append(_Name(alias, parent, name, True))
    return names


def _module_import(node: ast.Import, plan: MovePlan) -> _Name | None:
    """Return the move of ``import PACKAGE.MODULE as MODULE``, which binds the module's name.

    Such an import becomes ``from NEW_PACKAGE import NEW_MODULE`` when the module name
    changes. Any other ``import`` follows the dotted-name rule for any text.
    """
    if len(node.names) != 1:
        return None
    alias = node.names[0]
    package, _, stem = alias.name.rpartition(".")
    new = plan.modules.get(alias.name)
    if not package or alias.asname != stem or new is None or "." not in new:
        return None
    parent, _, name = new.rpartition(".")
    if name == stem:
        return None
    return _Name(ast.alias(name=stem), parent, name, True)


def _bound_names(
    text: str,
    tree: ast.Module,
    items: list[_Name],
    rebound: set[int],
    plan: MovePlan,
) -> tuple[dict[str, str], list[str]]:
    """Choose a new bound name for each renamed module that an import binds by its old name.

    The new bound name is the new module name. When the file uses that name, or two moved
    modules want it, the name gets its new package name as a prefix, such as ``direct_batch``.
    An import keeps the old name when code reads it in a way that a rename cannot follow.

    Returns:
        Old bound name to new bound name, and a note for each import that keeps its name.
    """
    wanted: dict[str, tuple[str, str]] = {}
    mixed = set()
    for item in items:
        if item.binds_old_name:
            choice = (item.name, item.parent.rpartition(".")[2])
            if wanted.setdefault(item.alias.name, choice) != choice:
                mixed.add(item.alias.name)
    if not wanted:
        return {}, []
    taken = _names_in_use(text)
    local = _other_bindings(tree, rebound)
    counts = Counter(name for name, _ in wanted.values())
    renames: dict[str, str] = {}
    notes = []
    for old, (name, package) in sorted(wanted.items()):
        reason = plan.kept_aliases.get(old)
        if reason is None and old in mixed:
            reason = "two moved modules use the name"
        if reason is None and old in local:
            reason = "a definition, parameter, keyword, or other import uses the name"
        if reason is None and taken is None:
            reason = "the file does not tokenize"
        if reason is None and taken is not None:
            options = [name] if counts[name] == 1 else []
            if package and package != name:
                options.append(f"{package}_{name}")
            free = [
                option
                for option in options
                if option not in taken
                and option not in _BUILTINS
                and option not in renames.values()
                and not keyword.iskeyword(option)
            ]
            if free:
                renames[old] = free[0]
                continue
            reason = "the new name is in use"
        notes.append(f"keeps the import name {old}: {reason}")
    return renames, notes


def _names_in_use(text: str) -> set[str] | None:
    """Return each name the code uses, except attribute names, or ``None`` on a token error."""
    names = set()
    previous = None
    try:
        for token in tokenize.generate_tokens(io.StringIO(text, newline="").readline):
            if token.type == tokenize.NAME and not (previous and previous.string == "."):
                names.add(token.string)
            if token.type not in _LAYOUT_TOKENS:
                previous = token
    except (tokenize.TokenError, SyntaxError):
        return None
    return names


def _other_bindings(tree: ast.Module, rebound: set[int]) -> set[str]:
    """Return the names that definitions, parameters, keywords, and other imports bind.

    The imports in ``rebound``, by ``id`` of their alias node, are the ones being renamed.
    """
    bound = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, ast.keyword) and node.arg:
            bound.add(node.arg)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            bound.update(
                (alias.asname or alias.name).split(".")[0]
                for alias in node.names
                if id(alias) not in rebound
            )
    return bound


def _alias_text(item: _Name, renames: dict[str, str]) -> str:
    """Return the text for one imported name after the move.

    A name that does not move keeps its text, and an explicit re-export such as
    ``name as name`` keeps its ``as`` part.
    """
    alias = item.alias
    original = alias.name + (f" as {alias.asname}" if alias.asname else "")
    if not item.module:
        return original
    if item.binds_old_name:
        bound = renames.get(alias.name, alias.name)
    else:
        bound = alias.asname or alias.name
    if bound == item.name and alias.asname != alias.name:
        return item.name
    return f"{item.name} as {bound}"


def _import_from_edit(
    node: ast.ImportFrom,
    names: list[_Name],
    renames: dict[str, str],
    lines: _Lines,
    edits: Edits,
) -> str | None:
    """Rewrite one ``from PACKAGE import`` statement.

    A statement whose names all go to one package changes in place, so its layout and
    comments stay. A statement whose names go to more packages becomes one statement for
    each package, and a comment at its end goes to each new statement.

    Returns:
        A problem when a person must edit the statement first, or ``None``.
    """
    texts = [_alias_text(item, renames) for item in names]
    original = [a.name + (f" as {a.asname}" if a.asname else "") for a in node.names]
    parents = list(dict.fromkeys(item.parent for item in names))
    if parents == [node.module] and texts == original:
        return None
    if "" in parents:
        return f"line {node.lineno}: a module moved to the repository root; edit this import"
    start = lines.at_byte(node.lineno, node.col_offset)
    module = _FROM_MODULE.match(edits.text, start)
    if len(parents) == 1 and module and module.group(1) == node.module:
        edits.add(module.start(1), module.end(1), parents[0])
        for alias, new in zip(node.names, texts, strict=True):
            alias_start = lines.at_byte(alias.lineno, alias.col_offset)
            alias_end = lines.at_byte(
                alias.end_lineno or alias.lineno, alias.end_col_offset or 0
            )
            edits.add(alias_start, alias_end, new)
        return None
    last = node.end_lineno or node.lineno
    end = lines.at_byte(last, node.end_col_offset or 0)
    line_start, line_end = lines.starts[node.lineno - 1], lines.starts[last]
    indent, rest = edits.text[line_start:start], edits.text[end:line_end].strip()
    if indent.strip() or (rest and not rest.startswith("#")):
        return f"line {node.lineno}: split this line before the move"
    if "#" in edits.text[start:end]:
        return f"line {node.lineno}: move the comments out of this import before the move"
    comment = f"  {rest}" if rest else ""
    groups: dict[str, list[str]] = {}
    for item, new in zip(names, texts, strict=True):
        groups.setdefault(item.parent, []).append(new)
    edits.add(
        line_start,
        line_end,
        "".join(
            f"{indent}from {parent} import {', '.join(items)}{comment}\n"
            for parent, items in groups.items()
        ),
    )
    return None


def _import_edits(tree: ast.Module, plan: MovePlan, lines: _Lines, edits: Edits) -> list[str]:
    """Rewrite ``import NAME`` statements whose one-part name is a moved package.

    A name with more parts follows the dotted-name rule for any text.

    Returns:
        A note for each such import without an ``as`` name, because its uses keep the old name.
    """
    notes = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Import):
            continue
        for alias in node.names:
            new = plan.modules.get(alias.name)
            if "." in alias.name or new is None:
                continue
            start = lines.at_byte(alias.lineno, alias.col_offset)
            edits.add(start, start + len(alias.name), new)
            if alias.asname is None:
                notes.append(f"line {node.lineno}: rename the uses of {alias.name} by hand")
    return notes


def _rename_names(text: str, renames: dict[str, str], lines: _Lines, edits: Edits) -> None:
    """Rename each use of an old bound name. An attribute with the same name keeps it."""
    if not renames:
        return
    previous = None
    for token in tokenize.generate_tokens(io.StringIO(text, newline="").readline):
        if (
            token.type == tokenize.NAME
            and token.string in renames
            and not (previous and previous.string == ".")
        ):
            start = lines.at_char(*token.start)
            edits.add(start, start + len(token.string), renames[token.string])
        if token.type not in _LAYOUT_TOKENS:
            previous = token


def _parts(path: str) -> list[str]:
    """Split a repository-relative path, where ``""`` is the repository root."""
    return path.split("/") if path else []


def _file_path_edits(text: str, path: str, plan: MovePlan, edits: Edits) -> bool:
    """Keep each ``Path(__file__)`` path on its folder or file after the move.

    Returns:
        Whether a moved file still has a ``__file__`` use that this rule could not follow.
    """
    new_path = plan.new_path(path)
    old_dirs, new_dirs = _parts(posixpath.dirname(path)), _parts(posixpath.dirname(new_path))
    followed = 0
    for match in _FILE_PATH.finditer(text):
        expression = _file_path(match, old_dirs, new_dirs, plan)
        if expression is None:
            continue
        followed += 1
        # ``/`` binds less tightly than ``.attr``, a call, or an index after the expression.
        joined = " / " in expression and not match["chain"]
        if joined and _FOLLOWING_ACCESS.match(text, match.end()):
            expression = f"({expression})"
        edits.add(match.start(), match.end(), expression)
    return path != new_path and len(_OWN_FILE.findall(text)) > followed


def _climb(style: str, levels: int) -> str:
    """Return the ``Path`` attribute text that goes up ``levels`` folders from the file's."""
    return f".parents[{levels}]" if style == "parents" else ".parent" * (levels + 1)


def _file_path(
    match: re.Match[str], old_dirs: list[str], new_dirs: list[str], plan: MovePlan
) -> str | None:
    """Return the ``Path(__file__)`` expression that names the same target after the move.

    The target is a folder above the file, or a path below that folder. A target that moves
    keeps its new place, and a target that stays keeps its place.

    Returns:
        The expression, or ``None`` when the new location cannot reach the target.
    """
    if match["index"] is not None:
        style, up = "parents", int(match["index"])
    elif match["parent"]:
        style, up = "parent", match["parent"].count(".parent") - 1
    else:
        style, up = "with_name", 0
    if up > len(old_dirs):
        return None
    base = old_dirs[: len(old_dirs) - up]
    new_base = _parts(plan.new_path("/".join(base))) if base else []
    pieces = ([match["name"]] if match["name"] else []) + _QUOTED.findall(match["chain"])
    segments = [part for piece in pieces for part in piece[1:-1].split("/") if part]
    if not segments:
        if new_dirs[: len(new_base)] != new_base:
            return None
        return match["base"] + _climb(style, len(new_dirs) - len(new_base))
    target = posixpath.normpath("/".join(base + segments))
    if target.startswith(".."):
        return None
    new_target = plan.new_path(target)
    if new_target == target and old_dirs == new_dirs:
        return match.group(0)
    quote = pieces[0][0]
    target_parts = _parts(new_target)
    rest = _parts(posixpath.relpath(new_target, "/".join(new_dirs) or "."))
    levels = 0
    while rest and rest[0] == "..":
        rest.pop(0)
        levels += 1
    # Keep the folder the expression names, such as the repository root, unless a path from
    # the file's own folder climbs fewer levels, as when the target moved along with the file.
    anchored = (
        new_dirs[: len(new_base)] == new_base and target_parts[: len(new_base)] == new_base
    )
    if style != "with_name" and anchored and len(new_dirs) - len(new_base) <= levels:
        prefix = match["base"] + _climb(style, len(new_dirs) - len(new_base))
        rest = target_parts[len(new_base) :]
    else:
        if style == "with_name" and levels == 0 and len(rest) == 1:
            return f"{match['base']}.with_name({quote}{rest[0]}{quote})"
        prefix = match["base"] + _climb("parents" if style == "parents" else "parent", levels)
    if len(pieces) == 1:
        return f"{prefix} / {quote}{'/'.join(rest)}{quote}"
    return prefix + "".join(f" / {quote}{part}{quote}" for part in rest)
