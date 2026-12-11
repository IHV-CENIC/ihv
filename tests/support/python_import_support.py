"""Read the modules that repository source files import, for import-direction tests."""

from __future__ import annotations

import ast
from collections.abc import Iterable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def imported_modules(path: Path) -> set[str]:
    """Return the absolute module names that one repository source file imports.

    Relative imports resolve against the file's package. Each name imported from a module
    also counts as a submodule, so ``from sensors import dashboard`` gives
    ``sensors.dashboard``.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    package = path.relative_to(REPO_ROOT).parent.parts
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else ()
            module = ".".join((*base, *([node.module] if node.module else [])))
            modules.add(module)
            modules.update(f"{module}.{alias.name}" for alias in node.names)
    return modules


def forbidden_imports(folders: Iterable[str], forbidden: str) -> dict[str, list[str]]:
    """Map each source file below ``folders`` to the ``forbidden`` modules it imports.

    Args:
        folders: Repository-relative folders whose Python files must not import ``forbidden``.
        forbidden: A dotted package name. The package and its submodules count.

    Returns:
        Repository-relative paths with the sorted offending module names. Clean files are
        left out, so an empty mapping means the direction holds.

    Raises:
        FileNotFoundError: If a folder does not exist, so a renamed folder cannot pass empty.
    """
    offenders = {}
    for folder in folders:
        if not (REPO_ROOT / folder).is_dir():
            raise FileNotFoundError(folder)
        for path in sorted((REPO_ROOT / folder).rglob("*.py")):
            names = sorted(
                name
                for name in imported_modules(path)
                if name == forbidden or name.startswith(f"{forbidden}.")
            )
            if names:
                offenders[str(path.relative_to(REPO_ROOT))] = names
    return offenders
