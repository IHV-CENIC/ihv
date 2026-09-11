"""Compare caught exception classes, bindings, and handler bodies in two source files."""

from __future__ import annotations

import argparse
import ast
import builtins
from collections import Counter
import importlib
from pathlib import Path


_ALLOWED_MODULES = {"json", "subprocess", "urllib.error", "psycopg2"}


def exception_namespace(tree: ast.Module) -> dict[str, object]:
    """Resolve supported imports and reject shadowed exception names."""

    namespace: dict[str, object] = dict(vars(builtins))
    imports = [
        node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
    ]
    bindings: Counter[str] = Counter()
    for imported_node in imports:
        for alias in imported_node.names:
            if alias.name == "*":
                raise ValueError("Wildcard imports are not supported")
            name = alias.asname or alias.name.split(".")[0]
            bindings[name] += 1
            namespace.pop(name, None)
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                if alias.name in _ALLOWED_MODULES and bindings[name] == 1:
                    imported = importlib.import_module(alias.name)
                    namespace[name] = (
                        imported if alias.asname else importlib.import_module(name)
                    )
        elif (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module in _ALLOWED_MODULES
        ):
            module = importlib.import_module(node.module)
            for alias in node.names:
                name = alias.asname or alias.name
                if bindings[name] == 1:
                    namespace[name] = getattr(module, alias.name)
    shadowed = {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del))
    }
    shadowed |= {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    shadowed |= {node.arg for node in ast.walk(tree) if isinstance(node, ast.arg)}
    shadowed |= {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ExceptHandler) and node.name is not None
    }
    for attribute_node in ast.walk(tree):
        if isinstance(attribute_node, ast.Attribute) and isinstance(
            attribute_node.ctx, (ast.Store, ast.Del)
        ):
            root = attribute_node.value
            while isinstance(root, ast.Attribute):
                root = root.value
            if isinstance(root, ast.Name):
                shadowed.add(root.id)
    for name in shadowed:
        namespace.pop(name, None)
    return namespace


def exception_types(node: ast.expr | None, namespace: dict[str, object]) -> tuple[type, ...]:
    """Resolve names and attributes without executing an exception expression."""

    if node is None:
        return (BaseException,)
    if isinstance(node, ast.Tuple):
        if any(isinstance(item, ast.Tuple) for item in node.elts):
            raise ValueError("Nested exception tuples are not supported")
        return tuple(kind for item in node.elts for kind in exception_types(item, namespace))

    def resolve(expression: ast.expr) -> object:
        """Resolve only statically named objects from the supported namespace."""

        if isinstance(expression, ast.Name) and expression.id in namespace:
            return namespace[expression.id]
        if isinstance(expression, ast.Attribute):
            return getattr(resolve(expression.value), expression.attr)
        raise ValueError(f"Unsupported or shadowed exception: {ast.unparse(expression)}")

    value = resolve(node)
    if not isinstance(value, type) or not issubclass(value, BaseException):
        raise ValueError(f"Not an exception class: {ast.unparse(node)}")
    return (value,)


def compare_handlers(before: str, after: str) -> int:
    """Require equal caught class sets and unchanged ordered handler bodies and bindings."""

    trees = [ast.parse(source) for source in (before, after)]
    handlers = [
        [node for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler)]
        for tree in trees
    ]
    if len(handlers[0]) != len(handlers[1]):
        raise ValueError("Handler count changed")
    contexts = [
        [
            type(node).__name__
            for node in ast.walk(tree)
            if isinstance(node, (ast.Try, ast.TryStar))
            for _ in node.handlers
        ]
        for tree in trees
    ]
    if contexts[0] != contexts[1]:
        raise ValueError("Exception-group handler context changed")
    namespaces = [exception_namespace(tree) for tree in trees]
    for old, new in zip(*handlers):
        if old.name != new.name or [ast.dump(n) for n in old.body] != [
            ast.dump(n) for n in new.body
        ]:
            raise ValueError("Handler binding or body changed")
        left = exception_types(old.type, namespaces[0])
        right = exception_types(new.type, namespaces[1])
        if not all(any(issubclass(t, other) for other in right) for t in left) or not all(
            any(issubclass(t, other) for other in left) for t in right
        ):
            raise ValueError("Caught exception classes changed")
    return len(handlers[0])


def main(argv: list[str] | None = None) -> int:
    """Compare two selected files without executing their source."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args(argv)
    count = compare_handlers(args.before.read_text(), args.after.read_text())
    print(f"{count} handlers preserve caught classes, bindings, and bodies")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
