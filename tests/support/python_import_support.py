"""Find forbidden imports in repository source files, for import-direction tests."""

from __future__ import annotations

import ast
from collections.abc import Iterable
from pathlib import Path

from dev.tools.python_source_facts import imported_names

REPO_ROOT = Path(__file__).resolve().parents[2]


def forbidden_imports(
    folders: Iterable[str], forbidden: str, *, recursive: bool = True
) -> dict[str, list[str]]:
    """Map each source file below ``folders`` to the ``forbidden`` modules it imports.

    Args:
        folders: Repository-relative folders whose Python files must not import ``forbidden``.
        forbidden: A dotted package name. The package and its submodules count.
        recursive: Whether to read the subfolders too. ``False`` reads only the files directly
            in each folder, for a rule about a folder's top level.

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
        pattern = "**/*.py" if recursive else "*.py"
        for path in sorted((REPO_ROOT / folder).glob(pattern)):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            package = path.relative_to(REPO_ROOT).parent.parts
            names = sorted(
                name
                for name in imported_names(ast.walk(tree), package)
                if name == forbidden or name.startswith(f"{forbidden}.")
            )
            if names:
                offenders[str(path.relative_to(REPO_ROOT))] = names
    return offenders
