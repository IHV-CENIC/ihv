"""Bind the names of one Python module and give each definition its symbol ID.

The scopes follow Python's rules for the names that the reader can see: definitions and
imports of the module, of each enclosing function, and of the class body that holds a
statement. A parameter or an assigned name hides an outer definition. A parameter with an
annotation also keeps the candidates of its types, so the reader can name the class whose
attributes it uses.

Each symbol ID is unique. A member's ID is the ID of its owner and its name, such as
``pkg.mod:Class.method``. When one body defines a name again, as a property setter or the
``else`` branch of a conditional definition does, the later definition adds ``@`` and its
line, such as ``pkg.mod:Class.size@12``, and its ``variant_of`` names the first ID.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass, field

from dev.analysis.python_syntax import DEFINITIONS, shallow_statements, stored_names
from dev.tools.python_source_facts import from_import_module


@dataclass
class Scope:
    """Names that one module, class, or function body binds.

    A value of ``bindings`` holds the candidates that the name can refer to, one for each
    definition or import that binds it, such as both imports of a ``try`` and ``except
    ImportError`` fallback. An empty value is a local variable. ``types`` holds the
    candidates of the types of each parameter with an annotation, such as ``box: Box``.
    """

    owner: str
    qualname: str
    kind: str
    bindings: dict[str, tuple[str, ...]] = field(default_factory=dict)
    types: dict[str, tuple[str, ...]] = field(default_factory=dict)


class Scopes:
    """Hold the open scopes of one module walk, its star imports, and its symbol IDs.

    Attributes:
        stack: The open scopes, the module first.
        stars: The modules of the star imports of the module.
        ids: The symbol ID of each definition node that a bound body holds.
        variant_of: The first ID of each later definition of one name.
    """

    def __init__(self, package: list[str]) -> None:
        self._package = package
        self.stack: list[Scope] = []
        self.stars: list[str] = []
        self.ids: dict[ast.AST, str] = {}
        self._taken: set[str] = set()
        self.variant_of: dict[str, str] = {}

    def bind_body(self, body: list[ast.stmt], scope: Scope) -> None:
        """Bind the local variables, then the definitions and imports, of one body."""

        statements = list(shallow_statements(body))
        for statement in statements:
            for name in stored_names(statement):
                scope.bindings.setdefault(name, ())
        for statement in statements:
            for name, target in self._definitions_and_imports(statement, scope):
                if target not in scope.bindings.get(name, ()):
                    scope.bindings[name] = (*scope.bindings.get(name, ()), target)

    def lookup(self, name: str, *, stars: bool = True) -> tuple[str, ...]:
        """Return the candidates of a name in the visible scopes.

        A class body is visible only to its own statements, as in Python. A local variable,
        a built-in, and an unknown name give no candidate. With ``stars``, a name that no
        scope binds can come from each star import of the module.

        Args:
            name: A name that the code of the innermost scope uses.
            stars: Whether the star imports can give the name.

        Returns:
            The candidates of the name.
        """

        scope = self._binding_scope(name)
        if scope is not None:
            return scope.bindings[name]
        return tuple(f"{star}.{name}" for star in self.stars) if stars else ()

    def types(self, name: str) -> tuple[str, ...]:
        """Return the candidates of the types of a parameter that the visible scopes bind.

        A name that no annotation types, or that a nearer scope binds again, gives none.
        """

        scope = self._binding_scope(name)
        return scope.types.get(name, ()) if scope is not None else ()

    def _binding_scope(self, name: str) -> Scope | None:
        """Return the nearest visible scope that binds a name, as Python looks it up."""

        for depth, scope in enumerate(reversed(self.stack)):
            if depth and scope.kind == "class":
                continue
            if name in scope.bindings:
                return scope
        return None

    def _definitions_and_imports(
        self, statement: ast.stmt, scope: Scope
    ) -> Iterator[tuple[str, str]]:
        """Yield each name that one statement defines or imports, with its candidate."""

        if isinstance(statement, DEFINITIONS):
            yield statement.name, self._define(statement, scope)
        elif isinstance(statement, ast.Import):
            for alias in statement.names:
                if alias.asname:
                    yield alias.asname, alias.name
                else:
                    top = alias.name.split(".")[0]
                    yield top, top
        elif isinstance(statement, ast.ImportFrom):
            base = from_import_module(statement, self._package)
            if base is None:
                return
            for alias in statement.names:
                if alias.name != "*":
                    yield alias.asname or alias.name, f"{base}.{alias.name}"
                elif scope.kind == "module":
                    self.stars.append(base)

    def _define(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, scope: Scope
    ) -> str:
        """Give one definition its unique symbol ID, as the module docstring describes."""

        separator = ":" if scope.kind == "module" else "."
        first = f"{scope.owner}{separator}{node.name}"
        symbol_id = first
        if first in self._taken:
            symbol_id = f"{first}@{node.lineno}"
            self.variant_of[symbol_id] = first
        self.ids[node] = symbol_id
        self._taken.add(symbol_id)
        return symbol_id
