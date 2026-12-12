"""Keep ``dev/tools/`` below ``dev/checks/``."""

from __future__ import annotations

from tests.support.python_import_support import forbidden_imports


def test_tools_import_no_check_module() -> None:
    """Checks run tools and shared source facts, so a tool never imports a check."""
    assert forbidden_imports(["dev/tools"], "dev.checks") == {}
