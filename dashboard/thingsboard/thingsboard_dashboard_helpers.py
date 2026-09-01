"""Project reusable ThingsBoard dashboard export data into tolerant layout indexes.

Layout-preserving generators use this module to inspect optional widgets, titles,
layout cells, and dimensions from existing exports once per generation. Strict template
traversal for generated widget payloads lives in :mod:`thingsboard_dashboard_templates`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

_DEFAULT_WIDGET_SIZE = (14, 10)


@dataclass(frozen=True)
class DashboardLayoutSource:
    """Hold reusable indexes decoded from one existing dashboard export.

    Attributes:
        main_layout: Existing default main-layout payload when object-shaped.
        widgets: Existing widget payloads keyed by widget ID.
        layout_cells: Existing main-layout cells keyed by widget ID.
        titles_by_widget_id: Non-empty rendered titles keyed by widget ID.
        widget_ids_by_title: Existing widget IDs keyed by rendered title.
        layout_cells_by_title: Existing layout cells keyed by rendered title.
        widget_size: Preferred existing dimensions or the caller's family default.
    """

    main_layout: dict[str, Any] | None
    widgets: dict[str, Any]
    layout_cells: dict[str, Any]
    titles_by_widget_id: dict[str, str]
    widget_ids_by_title: dict[str, str]
    layout_cells_by_title: dict[str, dict[str, Any]]
    widget_size: tuple[int, int]


def _main_layout_from_dashboard(dashboard: dict[str, Any] | None) -> dict[str, Any] | None:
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


def _dashboard_widgets(dashboard: dict[str, Any] | None) -> dict[str, Any]:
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


def _main_layout_widgets(main_layout: dict[str, Any] | None) -> dict[str, Any]:
    """Return the object-shaped widget map from a decoded main layout.

    Args:
        main_layout: Previously decoded default main-layout payload.

    Returns:
        Layout cells keyed by widget ID, or an empty dictionary when absent or malformed.
    """

    if main_layout is None:
        return {}
    widgets = main_layout.get("widgets")
    if not isinstance(widgets, dict):
        return {}
    return widgets


def _widget_titles_by_id(widgets: dict[str, Any]) -> dict[str, str]:
    """Return non-empty titles from an already decoded widget map.

    Args:
        widgets: Existing widget payloads keyed by widget ID.

    Returns:
        Non-empty rendered titles keyed by string widget ID.
    """

    result: dict[str, str] = {}
    for widget_id, widget in widgets.items():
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


def _preferred_widget_size(
    layout_cells: dict[str, Any],
    widgets: dict[str, Any],
) -> tuple[int, int]:
    """Return preferred dimensions from already decoded layout and widget maps.

    Args:
        layout_cells: Existing main-layout cells keyed by widget ID.
        widgets: Existing widget payloads keyed by widget ID.

    Returns:
        The first complete layout-cell or widget size, or the shared default ``(14, 10)``.
    """

    for cell in layout_cells.values():
        size = widget_size_from_payload(cell)
        if size is not None:
            return size
    for widget in widgets.values():
        size = widget_size_from_payload(widget)
        if size is not None:
            return size
    return _DEFAULT_WIDGET_SIZE


def dashboard_layout_source(
    dashboard: dict[str, Any] | None,
    *,
    default_size: tuple[int, int],
) -> DashboardLayoutSource:
    """Decode one reusable existing-dashboard layout source.

    The projection keeps the tolerant reader behavior used by generated dashboards while
    building the widget-ID, title, layout-cell, and preferred-size indexes once per source.

    Args:
        dashboard: Existing dashboard export to decode, or ``None``.
        default_size: Generator-family ``(width, height)`` fallback when the export provides
            no dashboard-specific dimensions.

    Returns:
        Typed layout source containing the decoded main layout and reusable indexes.
    """

    main_layout = _main_layout_from_dashboard(dashboard)
    widgets = _dashboard_widgets(dashboard)
    layout_cells = _main_layout_widgets(main_layout)
    titles_by_widget_id = _widget_titles_by_id(widgets)
    widget_ids_by_title = {
        title: widget_id for widget_id, title in titles_by_widget_id.items()
    }
    layout_cells_by_title = {
        title: cell
        for widget_id, title in titles_by_widget_id.items()
        if isinstance((cell := layout_cells.get(widget_id)), dict)
    }
    widget_size = _preferred_widget_size(layout_cells, widgets)
    if widget_size == _DEFAULT_WIDGET_SIZE:
        widget_size = default_size
    return DashboardLayoutSource(
        main_layout=main_layout,
        widgets=widgets,
        layout_cells=layout_cells,
        titles_by_widget_id=titles_by_widget_id,
        widget_ids_by_title=widget_ids_by_title,
        layout_cells_by_title=layout_cells_by_title,
        widget_size=widget_size,
    )


__all__ = [
    "DashboardLayoutSource",
    "dashboard_layout_source",
    "widget_size_from_payload",
]
