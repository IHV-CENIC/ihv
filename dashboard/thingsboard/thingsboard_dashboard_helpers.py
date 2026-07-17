"""Tolerant readers for reusable ThingsBoard dashboard export data.

Layout-preserving generators use this module to inspect optional widgets, titles,
layout cells, and dimensions from existing exports. Strict template traversal for
generated widget payloads lives in :mod:`thingsboard_dashboard_templates`.
"""

from __future__ import annotations

from typing import Any

DEFAULT_WIDGET_SIZE = (14, 10)


def main_layout_from_dashboard(dashboard: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return the main layout object from a ThingsBoard dashboard export when present.

    Navigates ``configuration → states → default → layouts → main`` and
    returns ``None`` when any segment is absent or has an unexpected type.

    Args:
        dashboard: Dashboard export to inspect.

    Returns:
        The ``main`` layout object, or ``None`` when the export does not contain a
        valid main layout.
    """
    if not isinstance(dashboard, dict):
        return None
    configuration = dashboard.get("configuration")
    if not isinstance(configuration, dict):
        return None
    states = configuration.get("states")
    if not isinstance(states, dict):
        return None
    default_state = states.get("default")
    if not isinstance(default_state, dict):
        return None
    layouts = default_state.get("layouts")
    if not isinstance(layouts, dict):
        return None
    main_layout = layouts.get("main")
    if not isinstance(main_layout, dict):
        return None
    return main_layout


def dashboard_widgets(dashboard: dict[str, Any] | None) -> dict[str, Any]:
    """Return the widget map from a dashboard export when it is object-shaped.

    Args:
        dashboard: Dashboard export to inspect.

    Returns:
        The ``configuration.widgets`` map, or an empty dictionary when the export does not
        contain an object-shaped widget map.
    """
    if not isinstance(dashboard, dict):
        return {}
    configuration = dashboard.get("configuration")
    if not isinstance(configuration, dict):
        return {}
    widgets = configuration.get("widgets")
    if not isinstance(widgets, dict):
        return {}
    return widgets


def main_layout_widgets(dashboard: dict[str, Any] | None) -> dict[str, Any]:
    """Return the default main-layout widget map when it is object-shaped.

    Args:
        dashboard: Dashboard export to inspect.

    Returns:
        The ``configuration.states.default.layouts.main.widgets`` map, or an empty
        dictionary when that path is absent or not object-shaped.
    """
    main_layout = main_layout_from_dashboard(dashboard)
    if main_layout is None:
        return {}
    widgets = main_layout.get("widgets")
    if not isinstance(widgets, dict):
        return {}
    return widgets


def widget_titles_by_id(dashboard: dict[str, Any] | None) -> dict[str, str]:
    """Return non-empty widget titles keyed by widget ID.

    Args:
        dashboard: Dashboard export to inspect.

    Returns:
        A mapping of widget IDs to their ``config.title`` values. Widgets with
        malformed IDs, payloads, configs, or blank titles are omitted.
    """
    result: dict[str, str] = {}
    for widget_id, widget in dashboard_widgets(dashboard).items():
        if not isinstance(widget_id, str) or not isinstance(widget, dict):
            continue
        config = widget.get("config")
        if not isinstance(config, dict):
            continue
        title = config.get("title")
        if isinstance(title, str) and title:
            result[widget_id] = title
    return result


def widget_size_from_payload(payload: Any) -> tuple[int, int] | None:
    """Return a widget ``(sizeX, sizeY)`` pair from an object-shaped payload.

    Args:
        payload: ThingsBoard widget or layout-cell payload to inspect.

    Returns:
        The integer ``sizeX``/``sizeY`` pair, or ``None`` when the payload is not an
        object or either dimension is missing or malformed.
    """
    if not isinstance(payload, dict):
        return None
    size_x = payload.get("sizeX")
    size_y = payload.get("sizeY")
    if isinstance(size_x, int) and isinstance(size_y, int):
        return size_x, size_y
    return None


def preferred_widget_size(dashboard: dict[str, Any] | None) -> tuple[int, int]:
    """Return the preferred widget size from a dashboard's layout cells.

    Inspects the main layout for the first widget cell with integer
    ``sizeX``/``sizeY`` attributes. Falls back to widget-level dimensions,
    then to the default ``(14, 10)`` grid size.

    Args:
        dashboard: A ThingsBoard dashboard export, or ``None``.

    Returns:
        A ``(width, height)`` pair in grid units.
    """
    for cell in main_layout_widgets(dashboard).values():
        size = widget_size_from_payload(cell)
        if size is not None:
            return size
    for widget in dashboard_widgets(dashboard).values():
        size = widget_size_from_payload(widget)
        if size is not None:
            return size
    return DEFAULT_WIDGET_SIZE


def preferred_widget_size_or_default(
    dashboard: dict[str, Any] | None,
    default_size: tuple[int, int],
) -> tuple[int, int]:
    """Return a dashboard widget size or a generator-specific default size.

    Generated dashboard families can use different default grid sizes. This helper treats
    the shared ``DEFAULT_WIDGET_SIZE`` returned by ``preferred_widget_size`` as "no
    dashboard-specific size found" so callers can keep their own default dimensions.

    Args:
        dashboard: Dashboard export to inspect for existing widget dimensions.
        default_size: Generator-specific ``(width, height)`` pair to use when no
            dashboard-specific dimensions are available.

    Returns:
        The first dashboard-specific widget size, or ``default_size`` when the export
        does not provide one.
    """
    size = preferred_widget_size(dashboard)
    if size != DEFAULT_WIDGET_SIZE:
        return size
    return default_size


__all__ = [
    "DEFAULT_WIDGET_SIZE",
    "dashboard_widgets",
    "main_layout_from_dashboard",
    "main_layout_widgets",
    "preferred_widget_size",
    "preferred_widget_size_or_default",
    "widget_size_from_payload",
    "widget_titles_by_id",
]
