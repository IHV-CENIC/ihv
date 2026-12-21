"""Read the symbols of one Python module and the names that its code refers to.

The reader follows Python's scope rules for the names it can see: definitions and imports
of the module, of each enclosing function, and of the class body that holds a statement.
A parameter or an assigned name hides an outer definition. The first parameter of a method
names its class, so ``self.step`` is a member of that class. An attribute of any other
object becomes ``?.name``, because the reader does not infer types.

Each reference names its caller: the module for module-level code, a class for its body,
bases, and decorators, or a function for its body, decorators, defaults, and annotations.
Docstrings and the strings of ``__all__`` are not references.

Each symbol ID is unique. A member's ID is the ID of its owner and its name, such as
``pkg.mod:Class.method``. When one body defines a name again, as a property setter or the
``else`` branch of a conditional definition does, the later definition adds ``@`` and its
line, such as ``pkg.mod:Class.size@12``, and its ``variant_of`` names the first ID.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dev.analysis.records import unknown_attribute
from dev.analysis.symbol_table import text_candidates
from dev.tools.python_source_facts import from_import_module, package_parts

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_SCRIPT_STATEMENTS = (ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)


@dataclass(frozen=True)
class RawReference:
    """One name that code refers to, before the symbol table resolves it.

    Attributes:
        caller: Symbol ID of the module, class, or function whose code holds the name.
        candidate: The name as ``symbol_table`` candidates write it.
        kind: ``call``, ``read``, ``import``, or ``string``.
        line: Source line of the name.
    """

    caller: str
    candidate: str
    kind: str
    line: int


@dataclass(frozen=True)
class ModuleFacts:
    """The symbol records and raw references of one module."""

    symbols: list[dict[str, Any]]
    references: list[RawReference]


@dataclass
class _Scope:
    """Names that one module, class, or function body binds.

    A value holds the candidates that the name can refer to, one for each definition or
    import that binds it, such as both imports of a ``try`` and ``except ImportError``
    fallback. An empty value is a local variable.
    """

    owner: str
    qualname: str
    kind: str
    bindings: dict[str, tuple[str, ...]] = field(default_factory=dict)


def read_module(module: str, file: str, tree: ast.Module, *, test: bool) -> ModuleFacts:
    """Read the symbols and raw references of one parsed module.

    Args:
        module: Absolute module name, such as ``pkg.mod``.
        file: Repository-relative path of the module.
        tree: Parsed source of the module.
        test: Whether the module belongs to the test suite.

    Returns:
        The module record first, then one record for each class, function, and method in
        source order, and the raw references of all their code.
    """

    return _Reader(module, file, test).read(tree)


class _Reader:
    """Walk one module once and keep its symbols, bindings, and references."""

    def __init__(self, module: str, file: str, test: bool) -> None:
        self.module = module
        self.file = file
        self.test = test
        self.package = package_parts(Path(file))
        self.symbols: list[dict[str, Any]] = []
        self.references: list[RawReference] = []
        self.stack: list[_Scope] = []
        self.stars: list[str] = []
        self.ids: dict[ast.AST, str] = {}
        self.taken: set[str] = set()
        self.variant_of: dict[str, str] = {}
        self.code_texts: dict[ast.AST, str] = {}

    def read(self, tree: ast.Module) -> ModuleFacts:
        """Return the facts of the module tree."""

        scope = _Scope(self.module, "", "module")
        self._bind_body(tree.body, scope)
        record = self._record(self.module, tree, "module", None, "")
        record["main_guard"] = any(_is_main_guard(node) for node in tree.body)
        record["runs_on_import"] = any(_does_work(node) for node in tree.body)
        record["aliases"] = {
            name: imports
            for name, targets in scope.bindings.items()
            if (imports := [target for target in targets if ":" not in target])
        }
        record["star_imports"] = self.stars
        self.symbols.append(record)
        self.stack.append(scope)
        self._visit_body(tree.body, self.module)
        return ModuleFacts(self.symbols, self.references)

    def _record(
        self, symbol_id: str, node: ast.AST, kind: str, parent: str | None, qualname: str
    ) -> dict[str, Any]:
        """Build the symbol record of one module, class, or function node."""

        if isinstance(node, _DEFINITIONS):
            name = node.name
            start = min([node.lineno, *(item.lineno for item in node.decorator_list)])
            end = node.end_lineno or node.lineno
            docstring = ast.get_docstring(node) or ""
            decorators = [self._decorator_name(item) for item in node.decorator_list]
            signature = _signature(node)
        else:
            assert isinstance(node, ast.Module)
            name = self.module.rsplit(".", 1)[-1]
            start = 1
            end = max((getattr(item, "end_lineno", 1) or 1 for item in node.body), default=1)
            docstring = ast.get_docstring(node) or ""
            decorators = []
            signature = ""
        return {
            "symbol_id": symbol_id,
            "language": "python",
            "kind": kind,
            "name": name,
            "module": self.module,
            "qualname": qualname,
            "parent": parent,
            "file": self.file,
            "start_line": start,
            "end_line": end,
            "signature": signature,
            "docstring": docstring,
            "decorators": decorators,
            "bases": [],
            "test": self.test,
            "main_guard": False,
            "runs_on_import": False,
            "aliases": {},
            "star_imports": [],
            "variant_of": self.variant_of.get(symbol_id),
            "code_hash": hashlib.sha256(
                _code_text(node, self.code_texts).encode("utf-8")
            ).hexdigest()[:16],
        }

    def _bind_body(self, body: list[ast.stmt], scope: _Scope) -> None:
        """Bind the local variables, then the definitions and imports, of one body."""

        statements = list(_shallow_statements(body))
        for statement in statements:
            for name in _stored_names(statement):
                scope.bindings.setdefault(name, ())
        for statement in statements:
            for name, target in self._definitions_and_imports(statement, scope):
                if target not in scope.bindings.get(name, ()):
                    scope.bindings[name] = (*scope.bindings.get(name, ()), target)

    def _definitions_and_imports(
        self, statement: ast.stmt, scope: _Scope
    ) -> Iterator[tuple[str, str]]:
        """Yield each name that one statement defines or imports, with its candidate."""

        if isinstance(statement, _DEFINITIONS):
            yield statement.name, self._define(statement, scope)
        elif isinstance(statement, ast.Import):
            for alias in statement.names:
                if alias.asname:
                    yield alias.asname, alias.name
                else:
                    top = alias.name.split(".")[0]
                    yield top, top
        elif isinstance(statement, ast.ImportFrom):
            base = from_import_module(statement, self.package)
            if base is None:
                return
            for alias in statement.names:
                if alias.name != "*":
                    yield alias.asname or alias.name, f"{base}.{alias.name}"
                elif scope.kind == "module":
                    self.stars.append(base)

    def _define(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, scope: _Scope
    ) -> str:
        """Give one definition its unique symbol ID, as the module docstring describes."""

        separator = ":" if scope.kind == "module" else "."
        first = f"{scope.owner}{separator}{node.name}"
        symbol_id = first
        if first in self.taken:
            symbol_id = f"{first}@{node.lineno}"
            self.variant_of[symbol_id] = first
        self.ids[node] = symbol_id
        self.taken.add(symbol_id)
        return symbol_id

    def _visit_body(self, body: list[ast.stmt], caller: str) -> None:
        """Visit the statements of one body, without its docstring."""

        start = 1 if body and _is_docstring(body[0]) else 0
        for statement in body[start:]:
            self._visit(statement, caller)

    def _visit(self, node: ast.AST, caller: str) -> None:
        """Record the references of one node and of the nodes below it."""

        if isinstance(node, _FUNCTIONS):
            self._function(node, caller)
        elif isinstance(node, ast.ClassDef):
            self._class(node, caller)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                self._reference(caller, alias.name, "import", node.lineno)
        elif isinstance(node, ast.ImportFrom):
            self._import_from(node, caller)
        elif _sets_all(node):
            return
        elif isinstance(node, ast.Call):
            self._expression(node.func, caller, "call")
            for child in [*node.args, *node.keywords]:
                self._visit(child, caller)
        elif isinstance(node, (ast.Name, ast.Attribute)):
            self._expression(node, caller, "read")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            self._string(node.value, node.lineno, caller)
        else:
            for child in ast.iter_child_nodes(node):
                self._visit(child, caller)

    def _import_from(self, node: ast.ImportFrom, caller: str) -> None:
        """Record the module of a ``from`` import, and each imported name that is a module."""

        base = from_import_module(node, self.package)
        if base is None:
            return
        self._reference(caller, base, "import", node.lineno)
        for alias in node.names:
            if alias.name != "*":
                self._reference(caller, f"{base}.{alias.name}", "import", node.lineno)

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef, caller: str) -> None:
        """Record one function or method, then the references of its code."""

        outer = self.stack[-1]
        qualname = _join(outer.qualname, node.name)
        symbol_id = self.ids[node]
        kind = "method" if outer.kind == "class" else "function"
        record = self._record(symbol_id, node, kind, outer.owner, qualname)
        self.symbols.append(record)
        for item in [*node.decorator_list, *_argument_expressions(node.args)]:
            self._visit(item, symbol_id)
        if node.returns is not None:
            self._visit(node.returns, symbol_id)
        scope = _Scope(symbol_id, qualname, "function")
        arguments = [*node.args.posonlyargs, *node.args.args]
        for argument in [*arguments, *node.args.kwonlyargs, node.args.vararg, node.args.kwarg]:
            if argument is not None:
                scope.bindings[argument.arg] = ()
        if kind == "method" and arguments and "staticmethod" not in record["decorators"]:
            scope.bindings[arguments[0].arg] = (outer.owner,)
        self._bind_body(node.body, scope)
        self.stack.append(scope)
        self._visit_body(node.body, symbol_id)
        self.stack.pop()

    def _class(self, node: ast.ClassDef, caller: str) -> None:
        """Record one class, then the references of its bases, decorators, and body."""

        outer = self.stack[-1]
        qualname = _join(outer.qualname, node.name)
        symbol_id = self.ids[node]
        record = self._record(symbol_id, node, "class", outer.owner, qualname)
        record["bases"] = [self._base_candidate(base) for base in node.bases]
        self.symbols.append(record)
        for item in [*node.decorator_list, *node.bases, *node.keywords]:
            self._visit(item, symbol_id)
        scope = _Scope(symbol_id, qualname, "class")
        self._bind_body(node.body, scope)
        self.stack.append(scope)
        self._visit_body(node.body, symbol_id)
        self.stack.pop()

    def _decorator_name(self, node: ast.expr) -> str:
        """Return the dotted name of a decorator, without its call arguments.

        An imported first name gives its import, so ``@fixture`` after ``from pytest import
        fixture`` is ``pytest.fixture``. Any other name keeps its source text.
        """

        target = node.func if isinstance(node, ast.Call) else node
        base, attributes = _attribute_chain(target)
        if isinstance(base, ast.Name):
            imports = [item for item in self._lookup(base.id, stars=False) if ":" not in item]
            if imports:
                return ".".join([imports[0], *attributes])
        return ast.unparse(target)

    def _base_candidate(self, node: ast.expr) -> str:
        """Return the candidate of a base class, or its source text for an unknown name."""

        if isinstance(node, ast.Subscript):
            node = node.value
        base, attributes = _attribute_chain(node)
        if isinstance(base, ast.Name):
            targets = self._lookup(base.id)
            if targets:
                return ".".join([targets[0], *attributes])
        return ast.unparse(node)

    def _expression(self, node: ast.expr, caller: str, kind: str) -> None:
        """Record a name or an attribute chain, or visit any other expression."""

        if not isinstance(node, (ast.Name, ast.Attribute)):
            self._visit(node, caller)
            return
        base, attributes = _attribute_chain(node)
        if isinstance(base, ast.Name):
            targets = self._lookup(base.id)
            for target in targets:
                self._reference(caller, ".".join([target, *attributes]), kind, node.lineno)
            if targets:
                return
            if not attributes:
                return
        else:
            self._visit(base, caller)
        for index, attribute in enumerate(attributes):
            last = index == len(attributes) - 1
            self._reference(
                caller, unknown_attribute(attribute), kind if last else "read", node.lineno
            )

    def _string(self, text: str, line: int, caller: str) -> None:
        """Record the names in a string, and the string itself when it is one identifier."""

        for candidate in text_candidates(text):
            self._reference(caller, candidate, "string", line)
        if text.isidentifier():
            self._reference(caller, unknown_attribute(text), "string", line)

    def _lookup(self, name: str, *, stars: bool = True) -> tuple[str, ...]:
        """Return the candidates of a name in the visible scopes.

        A class body is visible only to its own statements, as in Python. A local variable,
        a built-in, and an unknown name give no candidate. With ``stars``, a name that no
        scope binds can come from each star import of the module.
        """

        for depth, scope in enumerate(reversed(self.stack)):
            if depth and scope.kind == "class":
                continue
            if name in scope.bindings:
                return scope.bindings[name]
        return tuple(f"{star}.{name}" for star in self.stars) if stars else ()

    def _reference(self, caller: str, candidate: str, kind: str, line: int) -> None:
        """Keep one raw reference."""

        self.references.append(RawReference(caller, candidate, kind, line))


def _join(prefix: str, name: str) -> str:
    """Join a qualified-name prefix and a name."""

    return f"{prefix}.{name}" if prefix else name


def _shallow_statements(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Yield the statements of a body, also inside blocks, but not inside definitions."""

    for statement in body:
        yield statement
        if isinstance(statement, _DEFINITIONS):
            continue
        for name in ("body", "orelse", "finalbody"):
            yield from _shallow_statements(getattr(statement, name, []))
        for handler in getattr(statement, "handlers", []):
            yield from _shallow_statements(handler.body)
        for case in getattr(statement, "cases", []):
            yield from _shallow_statements(case.body)


def _stored_names(statement: ast.stmt) -> Iterator[str]:
    """Yield the names that one statement assigns in its own scope."""

    targets: list[ast.AST] = []
    if isinstance(statement, ast.Assign):
        targets = list(statement.targets)
    elif isinstance(statement, (ast.AnnAssign, ast.AugAssign, ast.For, ast.AsyncFor)):
        targets = [statement.target]
    elif isinstance(statement, (ast.With, ast.AsyncWith)):
        targets = [item.optional_vars for item in statement.items if item.optional_vars]
    elif isinstance(statement, (ast.Try, ast.TryStar)):
        yield from (handler.name for handler in statement.handlers if handler.name)
    elif isinstance(statement, ast.Match):
        for case in statement.cases:
            for node in ast.walk(case.pattern):
                if isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
                    yield node.name
                elif isinstance(node, ast.MatchMapping) and node.rest:
                    yield node.rest
    for target in targets:
        for node in ast.walk(target):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                yield node.id
    for child in ast.iter_child_nodes(statement):
        if isinstance(child, (ast.stmt, ast.excepthandler, ast.match_case)):
            continue
        for node in ast.walk(child):
            if isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
                yield node.target.id


def _attribute_chain(node: ast.expr) -> tuple[ast.expr, list[str]]:
    """Split ``a.b.c`` into the base expression ``a`` and the attribute names ``b`` and ``c``.

    The base can be any expression, such as a call in ``make().attr``.
    """

    attributes: list[str] = []
    while isinstance(node, ast.Attribute):
        attributes.insert(0, node.attr)
        node = node.value
    return node, attributes


def _argument_expressions(arguments: ast.arguments) -> Iterator[ast.expr]:
    """Yield the defaults and annotations of a function's parameters."""

    yield from arguments.defaults
    yield from (item for item in arguments.kw_defaults if item is not None)
    parameters = [
        *arguments.posonlyargs,
        *arguments.args,
        *arguments.kwonlyargs,
        arguments.vararg,
        arguments.kwarg,
    ]
    yield from (item.annotation for item in parameters if item and item.annotation)


def _signature(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> str:
    """Return the first line of a definition, without its decorators."""

    if isinstance(node, ast.ClassDef):
        parts = [ast.unparse(item) for item in [*node.bases, *node.keywords]]
        return f"class {node.name}({', '.join(parts)})" if parts else f"class {node.name}"
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    returns = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    return f"{prefix} {node.name}({ast.unparse(node.args)}){returns}"


def _code_text(node: ast.AST, texts: dict[ast.AST, str]) -> str:
    """Return the syntax tree of a node as text, without the parts that do not run.

    Like ``ast.dump`` without positions, the text leaves out the format and the comments. It
    also leaves out each statement that is only a string, such as a docstring. So a change of
    format, a comment, or a docstring keeps the text the same. A field that is ``None`` or an
    empty list is left out too, so a newer Python with a new empty field keeps the text.

    Args:
        node: A module, class, function, or a part of one.
        texts: The text of each definition that this walk already made. The text of a module
            holds the text of its functions, so a later function record reads it from here.
    """

    if node in texts:
        return texts[node]
    fields = []
    for name, value in ast.iter_fields(node):
        if isinstance(value, list):
            items = [
                _code_text(item, texts) if isinstance(item, ast.AST) else repr(item)
                for item in value
                if not (isinstance(item, ast.stmt) and _is_docstring(item))
            ]
            if items:
                fields.append(f"{name}=[{', '.join(items)}]")
        elif isinstance(value, ast.AST):
            fields.append(f"{name}={_code_text(value, texts)}")
        elif value is not None:
            fields.append(f"{name}={value!r}")
    text = f"{type(node).__name__}({', '.join(fields)})"
    if isinstance(node, _DEFINITIONS):
        texts[node] = text
    return text


def _is_docstring(statement: ast.stmt) -> bool:
    """Return whether a statement is a string expression, as a docstring is."""

    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def _sets_all(node: ast.AST) -> bool:
    """Return whether a statement sets ``__all__``, whose strings only list exports."""

    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
        targets = [node.target]
    else:
        return False
    return any(isinstance(target, ast.Name) and target.id == "__all__" for target in targets)


def _is_main_guard(statement: ast.stmt) -> bool:
    """Return whether a module statement is ``if __name__ == "__main__":``."""

    if not isinstance(statement, ast.If) or not isinstance(statement.test, ast.Compare):
        return False
    test = statement.test
    if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
        return False
    sides = {ast.unparse(test.left), ast.unparse(test.comparators[0])}
    return sides == {"__name__", "'__main__'"}


def _does_work(statement: ast.stmt) -> bool:
    """Return whether a module statement does work on import, as a script does.

    A call statement, a loop, or a ``with`` block does work, also inside an ``if`` or
    ``try`` block. So does a ``raise`` at the top. The ``__main__`` guard and assignments,
    such as ``app = FastAPI()``, do not count.
    """

    if _is_main_guard(statement):
        return False
    if isinstance(statement, ast.Raise):
        return True
    return any(
        isinstance(item, _SCRIPT_STATEMENTS)
        or (isinstance(item, ast.Expr) and isinstance(item.value, (ast.Call, ast.Await)))
        for item in _shallow_statements([statement])
    )
