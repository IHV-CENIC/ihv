"""Shared helpers for ThingsBoard regression setup and export inspection.

The ThingsBoard regression tests often need to replace collaborators imported directly into
function globals. This module keeps that setup consistent and lets pytest's ``monkeypatch``
fixture own cleanup instead of each test restoring globals manually. Dashboard suites also
share strict traversal of the exported configuration and widget mappings.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import pytest


def dashboard_widget_by_id(
    payload: dict[str, object],
    widget_id: str,
) -> dict[str, object]:
    """Return one exported dashboard widget selected by stable ID.

    Args:
        payload: ThingsBoard dashboard export to inspect.
        widget_id: Exact key in the exported widget mapping.

    Returns:
        The object-shaped widget payload.

    Raises:
        AssertionError: If the dashboard or selected widget has an invalid shape.
        KeyError: If the widget ID is absent.
    """

    widget = _dashboard_widgets(payload)[widget_id]
    assert isinstance(widget, dict)
    return widget


def dashboard_widget_by_title(
    payload: dict[str, object],
    title: str,
) -> dict[str, object]:
    """Return one exported dashboard widget selected by stable title.

    Args:
        payload: ThingsBoard dashboard export to inspect.
        title: Exact configured widget title.

    Returns:
        The matching object-shaped widget payload.

    Raises:
        AssertionError: If the dashboard has an invalid shape or no matching widget.
    """

    for widget in _dashboard_widgets(payload).values():
        if not isinstance(widget, dict):
            continue
        config = widget.get("config")
        if isinstance(config, dict) and config.get("title") == title:
            return widget
    raise AssertionError(f"Dashboard widget {title!r} was not found")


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


def _dashboard_widgets(payload: dict[str, object]) -> dict[str, object]:
    """Return the object-shaped widget mapping from a dashboard export."""

    configuration = payload["configuration"]
    assert isinstance(configuration, dict)
    widgets = configuration["widgets"]
    assert isinstance(widgets, dict)
    return widgets


__all__ = [
    "dashboard_widget_by_id",
    "dashboard_widget_by_title",
    "patch_function_globals",
]
