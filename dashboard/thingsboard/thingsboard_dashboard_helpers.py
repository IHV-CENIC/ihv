"""Shared helpers for extracting template widgets from ThingsBoard dashboards."""

from __future__ import annotations

from typing import Any


def main_layout_from_dashboard(dashboard: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return the main layout object from a ThingsBoard dashboard export.

    Navigates ``configuration → states → default → layouts → main`` and
    returns ``None`` when any segment is absent or has an unexpected type.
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


def preferred_widget_size(dashboard: dict[str, Any] | None) -> tuple[int, int]:
    """Return the preferred widget size from a dashboard's layout cells.

    Inspects the main layout for the first widget cell with integer
    ``sizeX``/``sizeY`` attributes.  Falls back to widget-level dimensions,
    then to the provided defaults.

    Args:
        dashboard: A ThingsBoard dashboard export, or ``None``.

    Returns:
        A ``(width, height)`` pair in grid units.
    """
    main_layout = main_layout_from_dashboard(dashboard)
    if isinstance(main_layout, dict):
        layout_widgets = main_layout.get("widgets")
        if isinstance(layout_widgets, dict):
            for cell in layout_widgets.values():
                if not isinstance(cell, dict):
                    continue
                size_x = cell.get("sizeX")
                size_y = cell.get("sizeY")
                if isinstance(size_x, int) and isinstance(size_y, int):
                    return size_x, size_y
    if isinstance(dashboard, dict):
        configuration = dashboard.get("configuration")
        if isinstance(configuration, dict):
            widgets = configuration.get("widgets")
            if isinstance(widgets, dict):
                for widget in widgets.values():
                    if not isinstance(widget, dict):
                        continue
                    size_x = widget.get("sizeX")
                    size_y = widget.get("sizeY")
                    if isinstance(size_x, int) and isinstance(size_y, int):
                        return size_x, size_y
    return 14, 10


def first_widget_payload(configuration: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Return the first widget entry from a template dashboard configuration."""
    widgets = configuration.get("widgets")
    if not isinstance(widgets, dict) or not widgets:
        raise ValueError("Template dashboard has no widgets")
    widget_id = next(iter(widgets))
    widget = widgets[widget_id]
    if not isinstance(widget, dict):
        raise ValueError("Template widget is not an object")
    return widget_id, widget


def first_layout_payload(configuration: dict[str, Any], widget_id: str) -> dict[str, Any]:
    """Return the layout metadata corresponding to the template's first widget."""
    states = configuration.get("states")
    if not isinstance(states, dict):
        raise ValueError("Template dashboard has no states")
    default_state = states.get("default")
    if not isinstance(default_state, dict):
        raise ValueError("Template dashboard has no default state")
    layouts = default_state.get("layouts")
    if not isinstance(layouts, dict):
        raise ValueError("Template dashboard has no layouts")
    main_layout = layouts.get("main")
    if not isinstance(main_layout, dict):
        raise ValueError("Template dashboard has no main layout")
    widgets = main_layout.get("widgets")
    if not isinstance(widgets, dict):
        raise ValueError("Template main layout has no widgets")
    layout = widgets.get(widget_id)
    if not isinstance(layout, dict):
        raise ValueError("Template layout for first widget is missing")
    return layout


def first_datasource(widget: dict[str, Any]) -> dict[str, Any]:
    """Return the first datasource definition from a template widget payload."""
    config = widget.get("config")
    if not isinstance(config, dict):
        raise ValueError("Template widget config is missing")
    datasources = config.get("datasources")
    if not isinstance(datasources, list) or not datasources:
        raise ValueError("Template widget has no datasources")
    datasource = datasources[0]
    if not isinstance(datasource, dict):
        raise ValueError("Template datasource is not an object")
    return datasource


def first_datakey(datasource: dict[str, Any]) -> dict[str, Any]:
    """Return the first telemetry data-key template from a datasource payload."""
    data_keys = datasource.get("dataKeys")
    if not isinstance(data_keys, list) or not data_keys:
        raise ValueError("Template datasource has no data keys")
    data_key = data_keys[0]
    if not isinstance(data_key, dict):
        raise ValueError("Template data key is not an object")
    return data_key


def configure_timeseries_widget_settings(
    config: dict[str, Any],
    *,
    y_axis_label: str,
) -> None:
    """Apply the shared legend and y-axis settings used by generated chart widgets."""
    settings = config.get("settings")
    if not isinstance(settings, dict):
        return
    legend = settings.get("legendConfig")
    if isinstance(legend, dict):
        legend["direction"] = "row"
        legend["position"] = "bottom"
        legend["showAvg"] = False
        legend["showLatest"] = True
    y_axis = settings.get("yAxis")
    if isinstance(y_axis, dict):
        y_axis["label"] = y_axis_label
