"""Keep the ThingsBoard package independent of the dashboard generators."""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _imported_modules(path: Path) -> set[str]:
    """Return the absolute module names that one source file imports.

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


def test_thingsboard_modules_do_not_import_dashboard_generators() -> None:
    """Dashboard generators depend on the ThingsBoard package, never the reverse."""
    offenders = {
        str(path.relative_to(REPO_ROOT)): sorted(
            name
            for name in _imported_modules(path)
            if name == "sensors.dashboard" or name.startswith("sensors.dashboard.")
        )
        for path in sorted((REPO_ROOT / "sensors/thingsboard").rglob("*.py"))
    }
    assert {path: names for path, names in offenders.items() if names} == {}
