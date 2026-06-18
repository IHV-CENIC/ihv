"""Shared helpers for ThingsBoard test monkeypatch setup.

The ThingsBoard regression tests often need to replace collaborators imported directly into
function globals. This module keeps that setup consistent and lets pytest's ``monkeypatch``
fixture own cleanup instead of each test restoring globals manually.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import pytest


def patch_function_globals(
    monkeypatch: pytest.MonkeyPatch,
    target: Callable[..., object],
    replacements: Mapping[str, object],
) -> dict[str, Any]:
    """Patch selected globals on a function under pytest monkeypatch cleanup.

    Args:
        monkeypatch: Active pytest monkeypatch fixture that records cleanup actions.
        target: Function whose ``__globals__`` mapping owns the imported collaborators.
        replacements: Global names and replacement objects to install for the test.

    Returns:
        The target function's globals mapping, so tests can make direct assertions about
        untouched collaborators when needed.

    Examples:
        >>> patch_function_globals(monkeypatch, collect_inventory, {"fetch_dashboards": fake})
        {...}
    """

    globals_dict = target.__globals__
    for name, replacement in replacements.items():
        monkeypatch.setitem(globals_dict, name, replacement)
    return globals_dict
