"""Read facts of Python syntax nodes for the symbol reader of ``python_symbols``.

Each function here reads one node and its children, and keeps no state. The facts are the
first line of a definition, its code text without format and docstrings, the statements and
names of a body, and whether a module statement does work on import.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_SCRIPT_STATEMENTS = (ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)


def shallow_statements(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Yield the statements of a body, also inside blocks, but not inside definitions."""

    for statement in body:
        yield statement
        if isinstance(statement, DEFINITIONS):
            continue
        for name in ("body", "orelse", "finalbody"):
            yield from shallow_statements(getattr(statement, name, []))
        for handler in getattr(statement, "handlers", []):
            yield from shallow_statements(handler.body)
        for case in getattr(statement, "cases", []):
            yield from shallow_statements(case.body)


def stored_names(statement: ast.stmt) -> Iterator[str]:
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


def attribute_chain(node: ast.expr) -> tuple[ast.expr, list[str]]:
    """Split ``a.b.c`` into the base expression ``a`` and the attribute names ``b`` and ``c``.

    The base can be any expression, such as a call in ``make().attr``.
    """

    attributes: list[str] = []
    while isinstance(node, ast.Attribute):
        attributes.insert(0, node.attr)
        node = node.value
    return node, attributes


def argument_expressions(arguments: ast.arguments) -> Iterator[ast.expr]:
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


def annotation_types(node: ast.expr) -> list[ast.expr]:
    """Return the names of the types that a value of an annotation can have.

    A name or a dotted name is one type. A string annotation, a union with ``|``,
    ``Optional``, and ``Union`` give the types in them, and ``None`` gives none. Any other
    form, such as the container ``list[Box]``, gives no type, because the value is not of
    the types in it.

    Args:
        node: The annotation of a parameter.

    Returns:
        Each name or attribute expression of a type, such as ``Box`` or ``shapes.Box``.
    """

    if isinstance(node, (ast.Name, ast.Attribute)):
        return [node]
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            return annotation_types(ast.parse(node.value, mode="eval").body)
        except SyntaxError:
            return []
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return [*annotation_types(node.left), *annotation_types(node.right)]
    if isinstance(node, ast.Subscript):
        base, attributes = attribute_chain(node.value)
        name = attributes[-1] if attributes else base.id if isinstance(base, ast.Name) else ""
        if name in ("Optional", "Union"):
            items = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
            return [item for element in items for item in annotation_types(element)]
    return []


def signature(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> str:
    """Return the first line of a definition, without its decorators."""

    if isinstance(node, ast.ClassDef):
        parts = [ast.unparse(item) for item in [*node.bases, *node.keywords]]
        return f"class {node.name}({', '.join(parts)})" if parts else f"class {node.name}"
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    returns = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    return f"{prefix} {node.name}({ast.unparse(node.args)}){returns}"


def code_text(node: ast.AST, texts: dict[ast.AST, str]) -> str:
    """Return the syntax tree of a node as text, without the parts that do not run.

    Like ``ast.dump`` without positions, the text leaves out the format and the comments. It
    also leaves out each statement that is only a string, such as a docstring. So a change of
    format, a comment, or a docstring keeps the text the same. A field that is ``None`` or an
    empty list is left out too, so a newer Python with a new empty field keeps the text.

    Args:
        node: A module, class, function, or a part of one.
        texts: The text of each definition that this walk already made. The text of a module
            holds the text of its functions, so a later function record reads it from here.

    Returns:
        The text of the node.
    """

    if node in texts:
        return texts[node]
    fields = []
    for name, value in ast.iter_fields(node):
        if isinstance(value, list):
            items = [
                code_text(item, texts) if isinstance(item, ast.AST) else repr(item)
                for item in value
                if not (isinstance(item, ast.stmt) and is_docstring(item))
            ]
            if items:
                fields.append(f"{name}=[{', '.join(items)}]")
        elif isinstance(value, ast.AST):
            fields.append(f"{name}={code_text(value, texts)}")
        elif value is not None:
            fields.append(f"{name}={value!r}")
    text = f"{type(node).__name__}({', '.join(fields)})"
    if isinstance(node, DEFINITIONS):
        texts[node] = text
    return text


def is_docstring(statement: ast.stmt) -> bool:
    """Return whether a statement is a string expression, as a docstring is."""

    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def sets_all(node: ast.AST) -> bool:
    """Return whether a statement sets ``__all__``, whose strings only list exports."""

    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
        targets = [node.target]
    else:
        return False
    return any(isinstance(target, ast.Name) and target.id == "__all__" for target in targets)


def is_main_guard(statement: ast.stmt) -> bool:
    """Return whether a module statement is ``if __name__ == "__main__":``."""

    if not isinstance(statement, ast.If) or not isinstance(statement.test, ast.Compare):
        return False
    test = statement.test
    if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
        return False
    sides = {ast.unparse(test.left), ast.unparse(test.comparators[0])}
    return sides == {"__name__", "'__main__'"}


def does_work(statement: ast.stmt) -> bool:
    """Return whether a module statement does work on import, as a script does.

    A call statement, a loop, or a ``with`` block does work, also inside an ``if`` or
    ``try`` block. So does a ``raise`` at the top. The ``__main__`` guard and assignments,
    such as ``app = FastAPI()``, do not count.
    """

    if is_main_guard(statement):
        return False
    if isinstance(statement, ast.Raise):
        return True
    return any(
        isinstance(item, _SCRIPT_STATEMENTS)
        or (isinstance(item, ast.Expr) and isinstance(item.value, (ast.Call, ast.Await)))
        for item in shallow_statements([statement])
    )
