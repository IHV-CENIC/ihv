"""Read the symbols of one Python module and the names that its code refers to.

The reader walks the module once. ``python_scopes`` binds the names that it can see and
gives each definition its symbol ID, and ``python_syntax`` reads the facts of each node.
The first parameter of a method names its class, so ``self.step`` is a member of that class.
A parameter with an annotation names its types, so ``box.size`` with ``box: Box`` is the
candidate ``<Box>?.size``, which the symbol table resolves through ``Box``. An attribute of
any other object becomes ``?.name``, because the reader does not infer other types.

Each reference names its caller: the module for module-level code, a class for its body,
bases, and decorators, or a function for its body, decorators, defaults, and annotations.
Docstrings and the strings of ``__all__`` are not references.
"""

from __future__ import annotations

import ast
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dev.analysis.python_scopes import Scope, Scopes
from dev.analysis.python_syntax import (
    DEFINITIONS,
    FUNCTIONS,
    annotation_types,
    argument_expressions,
    attribute_chain,
    code_text,
    does_work,
    is_docstring,
    is_main_guard,
    sets_all,
    signature,
)
from dev.analysis.records import unknown_attribute
from dev.analysis.symbol_table import text_candidates, typed_attribute
from dev.tools.python_source_facts import from_import_module, package_parts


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
        self.scopes = Scopes(self.package)
        self.code_texts: dict[ast.AST, str] = {}

    def read(self, tree: ast.Module) -> ModuleFacts:
        """Return the facts of the module tree."""

        scope = Scope(self.module, "", "module")
        self.scopes.bind_body(tree.body, scope)
        record = self._record(self.module, tree, "module", None, "")
        record["main_guard"] = any(is_main_guard(node) for node in tree.body)
        record["runs_on_import"] = any(does_work(node) for node in tree.body)
        record["aliases"] = {
            name: imports
            for name, targets in scope.bindings.items()
            if (imports := [target for target in targets if ":" not in target])
        }
        record["star_imports"] = self.scopes.stars
        self.symbols.append(record)
        self.scopes.stack.append(scope)
        self._visit_body(tree.body, self.module)
        return ModuleFacts(self.symbols, self.references)

    def _record(
        self, symbol_id: str, node: ast.AST, kind: str, parent: str | None, qualname: str
    ) -> dict[str, Any]:
        """Build the symbol record of one module, class, or function node."""

        if isinstance(node, DEFINITIONS):
            name = node.name
            start = min([node.lineno, *(item.lineno for item in node.decorator_list)])
            end = node.end_lineno or node.lineno
            docstring = ast.get_docstring(node) or ""
            decorators = [self._decorator_name(item) for item in node.decorator_list]
            first_line = signature(node)
        else:
            assert isinstance(node, ast.Module)
            name = self.module.rsplit(".", 1)[-1]
            start = 1
            end = max((getattr(item, "end_lineno", 1) or 1 for item in node.body), default=1)
            docstring = ast.get_docstring(node) or ""
            decorators = []
            first_line = ""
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
            "signature": first_line,
            "docstring": docstring,
            "decorators": decorators,
            "bases": [],
            "test": self.test,
            "main_guard": False,
            "runs_on_import": False,
            "aliases": {},
            "star_imports": [],
            "variant_of": self.scopes.variant_of.get(symbol_id),
            "code_hash": hashlib.sha256(
                code_text(node, self.code_texts).encode("utf-8")
            ).hexdigest()[:16],
        }

    def _visit_body(self, body: list[ast.stmt], caller: str) -> None:
        """Visit the statements of one body, without its docstring."""

        start = 1 if body and is_docstring(body[0]) else 0
        for statement in body[start:]:
            self._visit(statement, caller)

    def _visit(self, node: ast.AST, caller: str) -> None:
        """Record the references of one node and of the nodes below it."""

        if isinstance(node, FUNCTIONS):
            self._function(node, caller)
        elif isinstance(node, ast.ClassDef):
            self._class(node, caller)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                self._reference(caller, alias.name, "import", node.lineno)
        elif isinstance(node, ast.ImportFrom):
            self._import_from(node, caller)
        elif sets_all(node):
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

        outer = self.scopes.stack[-1]
        qualname = _join(outer.qualname, node.name)
        symbol_id = self.scopes.ids[node]
        kind = "method" if outer.kind == "class" else "function"
        record = self._record(symbol_id, node, kind, outer.owner, qualname)
        self.symbols.append(record)
        for item in [*node.decorator_list, *argument_expressions(node.args)]:
            self._visit(item, symbol_id)
        if node.returns is not None:
            self._visit(node.returns, symbol_id)
        scope = Scope(symbol_id, qualname, "function")
        arguments = [*node.args.posonlyargs, *node.args.args]
        for argument in [*arguments, *node.args.kwonlyargs, node.args.vararg, node.args.kwarg]:
            if argument is not None:
                scope.bindings[argument.arg] = ()
        for argument in [*arguments, *node.args.kwonlyargs]:
            if argument.annotation is None:
                continue
            found = (
                self._type_candidate(item) for item in annotation_types(argument.annotation)
            )
            if types := tuple(dict.fromkeys(item for item in found if item)):
                scope.types[argument.arg] = types
        if kind == "method" and arguments and "staticmethod" not in record["decorators"]:
            scope.bindings[arguments[0].arg] = (outer.owner,)
        self.scopes.bind_body(node.body, scope)
        self.scopes.stack.append(scope)
        self._visit_body(node.body, symbol_id)
        self.scopes.stack.pop()

    def _class(self, node: ast.ClassDef, caller: str) -> None:
        """Record one class, then the references of its bases, decorators, and body."""

        outer = self.scopes.stack[-1]
        qualname = _join(outer.qualname, node.name)
        symbol_id = self.scopes.ids[node]
        record = self._record(symbol_id, node, "class", outer.owner, qualname)
        record["bases"] = [self._base_candidate(base) for base in node.bases]
        self.symbols.append(record)
        for item in [*node.decorator_list, *node.bases, *node.keywords]:
            self._visit(item, symbol_id)
        scope = Scope(symbol_id, qualname, "class")
        self.scopes.bind_body(node.body, scope)
        self.scopes.stack.append(scope)
        self._visit_body(node.body, symbol_id)
        self.scopes.stack.pop()

    def _decorator_name(self, node: ast.expr) -> str:
        """Return the dotted name of a decorator, without its call arguments.

        An imported first name gives its import, so ``@fixture`` after ``from pytest import
        fixture`` is ``pytest.fixture``. Any other name keeps its source text.
        """

        target = node.func if isinstance(node, ast.Call) else node
        base, attributes = attribute_chain(target)
        if isinstance(base, ast.Name):
            imports = [
                item for item in self.scopes.lookup(base.id, stars=False) if ":" not in item
            ]
            if imports:
                return ".".join([imports[0], *attributes])
        return ast.unparse(target)

    def _base_candidate(self, node: ast.expr) -> str:
        """Return the candidate of a base class, or its source text for an unknown name."""

        if isinstance(node, ast.Subscript):
            node = node.value
        base, attributes = attribute_chain(node)
        if isinstance(base, ast.Name):
            targets = self.scopes.lookup(base.id)
            if targets:
                return ".".join([targets[0], *attributes])
        return ast.unparse(node)

    def _type_candidate(self, node: ast.expr) -> str | None:
        """Return the candidate of a type name in the scope around a function, if any."""

        base, attributes = attribute_chain(node)
        if not isinstance(base, ast.Name):
            return None
        targets = self.scopes.lookup(base.id)
        return ".".join([targets[0], *attributes]) if targets else None

    def _expression(self, node: ast.expr, caller: str, kind: str) -> None:
        """Record a name or an attribute chain, or visit any other expression."""

        if not isinstance(node, (ast.Name, ast.Attribute)):
            self._visit(node, caller)
            return
        base, attributes = attribute_chain(node)
        if isinstance(base, ast.Name):
            targets = self.scopes.lookup(base.id)
            for target in targets:
                self._reference(caller, ".".join([target, *attributes]), kind, node.lineno)
            if targets or not attributes:
                return
            types = self.scopes.types(base.id)
            for type_candidate in types:
                self._reference(
                    caller, typed_attribute(type_candidate, attributes), kind, node.lineno
                )
            if types:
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

    def _reference(self, caller: str, candidate: str, kind: str, line: int) -> None:
        """Keep one raw reference."""

        self.references.append(RawReference(caller, candidate, kind, line))


def _join(prefix: str, name: str) -> str:
    """Join a qualified-name prefix and a name."""

    return f"{prefix}.{name}" if prefix else name
