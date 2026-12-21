"""Read immutable Python source facts for maintainability, analysis, and test-suite consumers.

Source selection, scoring and output policy stay with callers. Strict module facts
use canonical paths; direct forwarders retain lexical paths and immediate scope.
"""

from __future__ import annotations

import ast
import builtins
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from io import StringIO
import keyword
from pathlib import Path
import tokenize


@dataclass(frozen=True)
class FunctionRecord:
    """Describe one function found in a parsed Python module.

    ``line`` is the line of the ``def`` keyword, after any decorators. ``end_line`` is the
    last line of the body, so the span of an inner function lies in the span of its parent.
    """

    path: Path
    name: str
    line: int
    end_line: int
    body_key: str
    body_source: str
    body_tokens: tuple[str, ...]
    statement_count: int
    is_forwarder: bool


@dataclass(frozen=True)
class Forwarder:
    """Describe one single-call production function."""

    path: Path
    owner: str
    name: str
    line: int
    target: str


@dataclass(frozen=True)
class ParsedModule:
    """Retain the facts needed by both function and module analysis."""

    path: Path
    module_name: str
    line_count: int
    definition_count: int
    imports: frozenset[str]
    functions: tuple[FunctionRecord, ...]


def parse_modules(
    root: Path,
    paths: Iterable[Path],
) -> tuple[list[ParsedModule], list[tuple[Path, str]]]:
    """Parse distinct repository paths and collect their source failures.

    Args:
        root: Repository root for canonical paths and module identities.
        paths: Selected source paths. Each distinct path is read once in sorted order.

    Returns:
        Parsed modules and relative-path diagnostics for unreadable or invalid sources.
        Paths must resolve beneath the repository root, including diagnostic paths.
    """

    parsed_modules: list[ParsedModule] = []
    parse_failures: list[tuple[Path, str]] = []
    for path in sorted(set(paths)):
        try:
            parsed_modules.append(parse_module(root, path))
        except (OSError, SyntaxError, ValueError) as error:
            parse_failures.append((_relative_path(root, path), str(error)))
    return parsed_modules, parse_failures


def parse_module(root: Path, path: Path) -> ParsedModule:
    """Read canonical module facts, including nested function definitions.

    Args:
        root: Repository root for resolved paths and module names.
        path: Source path selected by the caller.

    Returns:
        Immutable module facts. Function order follows ``ast.walk``; definition counts
        cover only immediate module definitions. Imports come from ``imported_names`` over
        the whole tree, so they include relative imports and imports inside functions.
        They also hold candidate names such as ``pkg.mod.func`` that are not modules, so
        callers match them against known module names.

    Raises:
        OSError: If source cannot be read or its path cannot be resolved.
        SyntaxError: If Python cannot parse the source.
        ValueError: If source cannot be decoded or its resolved path is outside ``root``.
    """

    source, tree = _read_tree(path)
    relative_path = _relative_path(root, path)
    package = package_parts(relative_path)
    return ParsedModule(
        path=relative_path,
        module_name=module_name(relative_path),
        line_count=len(source.splitlines()),
        definition_count=sum(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            for node in tree.body
        ),
        imports=frozenset(imported_names(ast.walk(tree), package)),
        functions=tuple(
            _function_record(relative_path, node)
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ),
    )


def direct_forwarders(root: Path, path: Path) -> tuple[Forwarder, ...]:
    """Read direct module functions and immediate class methods that forward one call.

    Args:
        root: Lexical repository root used for display paths.
        path: Source path selected by the caller, including tracked symlink aliases.

    Returns:
        Forwarders in source order, retaining lexical paths and class owner names.
        Nested functions, conditional definitions and nested classes are omitted.

    Raises:
        OSError: If the source cannot be read.
        SyntaxError: If Python cannot parse the source.
        ValueError: If decoding fails or the lexical path is outside ``root``.
    """
    _, tree = _read_tree(path)
    relative = path.relative_to(root)
    records: list[Forwarder] = []
    for top_level in tree.body:
        owner = "<module>"
        nodes: list[ast.AST] = [top_level]
        if isinstance(top_level, ast.ClassDef):
            owner = top_level.name
            nodes = list(top_level.body)
        for node in nodes:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            call = _forwarding_call(_body_statements(node))
            if call is not None:
                records.append(
                    Forwarder(relative, owner, node.name, node.lineno, ast.unparse(call.func))
                )
    return tuple(records)


def collected_tests(tree: ast.Module) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    """Return the tests that pytest collects by default from one parsed test module.

    Args:
        tree: A parsed test module.

    Returns:
        Top-level ``test*`` functions, then ``test*`` methods of top-level ``Test*`` classes,
        each in source order. Helpers, nested functions and methods of other classes are left
        out.
    """
    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    tests = [node for node in tree.body if isinstance(node, functions)]
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            tests.extend(item for item in node.body if isinstance(item, functions))
    return [node for node in tests if node.name.startswith("test")]


def imported_names(nodes: Iterable[ast.AST], package: Sequence[str]) -> set[str]:
    """Return the absolute dotted names that the import statements in ``nodes`` name.

    Relative imports resolve against ``package``. Each name imported from a module also
    gives ``module.name``, because the name can be a submodule. Callers decide which
    names are real modules or files. A relative import that climbs above the top package
    cannot resolve, so it gives no names, and a ``*`` import gives only its module.

    Args:
        nodes: AST nodes to read, such as ``ast.walk(tree)``. A caller that skips blocks,
            such as ``if TYPE_CHECKING:``, passes only the nodes it keeps.
        package: The parts of the importing file's package. For ``pkg/sub/mod.py`` and
            ``pkg/sub/__init__.py`` this is ``("pkg", "sub")``.

    Returns:
        Dotted names. ``from . import c`` in package ``pkg.sub`` gives ``pkg.sub`` and
        ``pkg.sub.c``.
    """

    names: set[str] = set()
    for node in nodes:
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = from_import_module(node, package)
            if module is None:
                continue
            names.add(module)
            names.update(f"{module}.{alias.name}" for alias in node.names if alias.name != "*")
    return names


def from_import_module(node: ast.ImportFrom, package: Sequence[str]) -> str | None:
    """Return the absolute module of a ``from`` import, or ``None`` above the top package.

    Args:
        node: The ``from`` import.
        package: The parts of the importing file's package, as ``package_parts`` gives them.

    Returns:
        The dotted module name. ``from .. import c`` in package ``pkg.sub`` gives ``pkg``.
    """

    if node.level > len(package):
        return None
    base = package[: len(package) - node.level + 1] if node.level else ()
    return ".".join((*base, *([node.module] if node.module else [])))


def normalized_python(source: str) -> str:
    """Return the executable syntax of ``source`` without its comments or docstrings.

    Two sources with equal results differ only in documentation. Type comments stay,
    because type checkers read them.

    Args:
        source: Python source text.

    Returns:
        A dump of the parsed tree without docstrings and without position attributes.

    Raises:
        SyntaxError: If ``source`` is not valid Python.
    """
    return ast.dump(
        _StripDocstrings().visit(ast.parse(source, type_comments=True)),
        include_attributes=False,
    )


class _StripDocstrings(ast.NodeTransformer):
    """Remove documentation strings while retaining executable syntax."""

    def strip(self, node):
        """Remove one leading docstring from a module, class, or function."""
        if (
            node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            node.body = node.body[1:]
            if not node.body and not isinstance(node, ast.Module):
                node.body = [ast.Pass()]
        return self.generic_visit(node)

    visit_Module = strip
    visit_ClassDef = strip
    visit_FunctionDef = strip
    visit_AsyncFunctionDef = strip


def _read_tree(path: Path) -> tuple[str, ast.Module]:
    """Read UTF-8 source and retain its original path in parser diagnostics."""
    source = path.read_text(encoding="utf-8")
    return source, ast.parse(source, filename=str(path))


def _body_statements(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.stmt]:
    """Copy the body and omit only its leading literal docstring."""
    body = list(node.body)
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    return body


def _forwarding_call(body: Sequence[ast.stmt]) -> ast.Call | None:
    """Return a sole returned or expression call, preserving await and other exclusions."""
    statement = body[0] if len(body) == 1 else None
    if isinstance(statement, (ast.Return, ast.Expr)) and isinstance(statement.value, ast.Call):
        return statement.value
    return None


def _function_record(
    path: Path,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> FunctionRecord:
    """Build one normalized function record without its leading docstring.

    A forwarder has one call statement, either returned or used as an expression.
    """

    body = _body_statements(node)
    is_forwarder = _forwarding_call(body) is not None
    body_module = ast.Module(body=body, type_ignores=[])
    body_source = ast.unparse(body_module)
    return FunctionRecord(
        path=path,
        name=node.name,
        line=node.lineno,
        end_line=node.end_lineno or node.lineno,
        body_key=ast.dump(body_module, include_attributes=False),
        body_source=body_source,
        body_tokens=_source_tokens(body_source),
        statement_count=len(body),
        is_forwarder=is_forwarder,
    )


def _relative_path(root: Path, path: Path) -> Path:
    """Return a repository-relative path after resolving both operands."""

    return path.resolve().relative_to(root.resolve())


def _import_parts(path: Path) -> list[str]:
    """Return the import path parts of a repository-relative Python path, file stem last."""

    parts = list(path.with_suffix("").parts)
    if parts[:2] == ["mcp", "src"]:
        parts = parts[2:]
    return parts


def package_parts(path: Path) -> list[str]:
    """Return the package parts of a repository-relative Python path.

    The package of ``pkg/sub/mod.py`` and of ``pkg/sub/__init__.py`` is ``["pkg", "sub"]``.
    """

    return _import_parts(path)[:-1]


def module_name(path: Path) -> str:
    """Convert a repository-relative Python path to its absolute import name."""

    parts = _import_parts(path)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


_LAYOUT_TOKENS = frozenset(
    {
        tokenize.ENCODING,
        tokenize.ENDMARKER,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.NEWLINE,
        tokenize.NL,
    }
)
_BUILTIN_NAMES = frozenset(dir(builtins))


def _semantic_tokens(source: str) -> Iterable[tokenize.TokenInfo]:
    """Return the tokens of normalized function source, without layout tokens."""

    return (
        token
        for token in tokenize.generate_tokens(StringIO(source).readline)
        if token.type not in _LAYOUT_TOKENS
    )


def _source_tokens(source: str) -> tuple[str, ...]:
    """Return semantic Python tokens from normalized function source."""

    return tuple(token.string for token in _semantic_tokens(source))


def renamed_tokens(source: str) -> tuple[str, ...]:
    """Return the semantic tokens of normalized function source with its names numbered.

    Each name that is not a keyword, a builtin, an attribute after ``.``, or an f-string
    conversion after ``!`` becomes ``v0``, ``v1``, and so on, in the order of its first
    use. Two bodies that differ only in such names then give one token list. The token
    count does not change.

    Args:
        source: Normalized function source, such as ``FunctionRecord.body_source``.

    Returns:
        The tokens of ``_source_tokens``, with each such name replaced.
    """

    names: dict[str, str] = {}
    tokens: list[str] = []
    previous = ""
    for token in _semantic_tokens(source):
        text = token.string
        if (
            token.type == tokenize.NAME
            and previous not in {".", "!"}
            and not keyword.iskeyword(text)
            and text not in _BUILTIN_NAMES
        ):
            text = names.setdefault(text, f"v{len(names)}")
        tokens.append(text)
        previous = token.string
    return tuple(tokens)


__all__ = [
    "Forwarder",
    "FunctionRecord",
    "ParsedModule",
    "collected_tests",
    "direct_forwarders",
    "from_import_module",
    "imported_names",
    "module_name",
    "normalized_python",
    "package_parts",
    "parse_module",
    "parse_modules",
    "renamed_tokens",
]
