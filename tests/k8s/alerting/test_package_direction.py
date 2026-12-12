"""Keep ``k8s/alerting/`` a layer that its callers use but never import back."""

from __future__ import annotations

import ast
from pathlib import Path

from dev.tools.python_source_facts import imported_names
from tests.support.python_import_support import REPO_ROOT

ALERTING = REPO_ROOT / "k8s" / "alerting"
# The alert modules can use these repository packages and no others.
ALLOWED = ("common", "k8s.alerting", "k8s.runtime")
REPOSITORY_PACKAGES = {path.name for path in REPO_ROOT.iterdir() if path.is_dir()}


def _outside_imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return sorted(
        name
        for name in imported_names(ast.walk(tree), ("k8s", "alerting"))
        if name.split(".")[0] in REPOSITORY_PACKAGES
        and not any(name == allowed or name.startswith(f"{allowed}.") for allowed in ALLOWED)
    )


def test_alerting_imports_only_common_and_the_kubernetes_runtime() -> None:
    """The failure wrappers, the monitors, and the sensors call the alert path.

    The alert path never imports them, so any of them can send an alert without a cycle.
    """
    modules = sorted(ALERTING.glob("*.py"))
    offenders = {path.name: found for path in modules if (found := _outside_imports(path))}
    assert modules
    assert offenders == {}
