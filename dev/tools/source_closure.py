"""Find the repository files that staged Python code imports, for image and Mac payload lists.

A source list names the repository files that a build or an installer copies, with each file
at its repository path. A list works only when it is closed under imports: each staged
Python file must find every repository module that it imports. ``unstaged_imports`` reports
the gaps, and ``import_closure`` gives the smallest closed set for some entry files. The image
source-list test and the Mac payload test both use these functions.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from pathlib import Path, PurePosixPath

from dev.tools.python_source_facts import imported_names


def _runtime_nodes(node: ast.AST) -> Iterator[ast.AST]:
    """Yield each node below ``node``, except the bodies of ``if TYPE_CHECKING:`` blocks."""
    for child in ast.iter_child_nodes(node):
        yield child
        if isinstance(child, ast.If) and "TYPE_CHECKING" in {
            getattr(child.test, "id", None),
            getattr(child.test, "attr", None),
        }:
            for other in child.orelse:
                yield other
                yield from _runtime_nodes(other)
        else:
            yield from _runtime_nodes(child)


def _repository_imports(root: Path, path: str) -> set[str]:
    """Return the repository files that one Python file imports, from a static walk.

    The walk also reads imports inside functions, so a list stages a module that only one
    lazy path imports. It skips ``if TYPE_CHECKING:`` blocks, which never run. A name that
    resolves to no repository file is a third-party module.
    """
    tree = ast.parse((root / path).read_text(encoding="utf-8"))
    modules = imported_names(_runtime_nodes(tree), PurePosixPath(path).parent.parts)
    return {
        candidate
        for module in modules
        for candidate in (
            module.replace(".", "/") + ".py",
            module.replace(".", "/") + "/__init__.py",
        )
        if (root / candidate).is_file()
    }


def _package_inits_with_code(root: Path, path: str) -> set[str]:
    """Return each parent package ``__init__.py`` of one file that runs code on import.

    A list can leave out an ``__init__.py`` with only a docstring. Its package then imports
    as a namespace package, which acts the same while no installed package has that name.
    One with code must ship, or its package changes in the image or payload.
    """
    parts = PurePosixPath(path).parent.parts
    inits = (
        PurePosixPath(*parts[:depth], "__init__.py").as_posix()
        for depth in range(1, len(parts) + 1)
    )
    return {
        init
        for init in inits
        if (root / init).is_file()
        and any(
            not isinstance(node, ast.Expr | ast.ImportFrom)
            or (isinstance(node, ast.Expr) and not isinstance(node.value, ast.Constant))
            or (isinstance(node, ast.ImportFrom) and node.module != "__future__")
            for node in ast.parse((root / init).read_text(encoding="utf-8")).body
        )
    }


def direct_dependencies(root: Path, path: str) -> set[str]:
    """Return the repository files that one staged Python file needs at import time.

    Args:
        root: Repository root.
        path: Repository-relative path of a Python file.

    Returns:
        The files that it imports, and each parent ``__init__.py`` that runs code.
    """
    return _repository_imports(root, path) | _package_inits_with_code(root, path)


def unstaged_imports(
    root: Path, entries: Iterable[str], exempt: frozenset[str] = frozenset()
) -> set[tuple[str, str]]:
    """Return each staged Python file and repository module pair that the entries miss.

    Args:
        root: Repository root.
        entries: Repository-relative paths from a source list. An entry that ends in ``/``
            stages each Python file under that folder.
        exempt: Staged files that another image or payload imports, so their own imports
            need not resolve here.

    Returns:
        ``(staged file, missing module file)`` pairs. An empty set means the list is closed
        under imports.
    """
    staged = {
        path.relative_to(root).as_posix()
        for item in entries
        for path in ((root / item).rglob("*.py") if item.endswith("/") else [root / item])
    }
    return {
        (source, module)
        for source in staged - exempt
        if source.endswith(".py")
        for module in direct_dependencies(root, source) - staged
    }


def import_closure(root: Path, paths: Iterable[str]) -> set[str]:
    """Return the given repository files and each file that they import, at any depth.

    Args:
        root: Repository root.
        paths: Repository-relative entry files. A non-Python entry stays in the result.

    Returns:
        The smallest set that holds the entries and is closed under imports.
    """
    closure: set[str] = set()
    pending = list(paths)
    while pending:
        path = pending.pop()
        if path not in closure:
            closure.add(path)
            if path.endswith(".py"):
                pending.extend(direct_dependencies(root, path))
    return closure
