"""Read required payload sections from ThingsBoard dashboard templates.

Generated dashboard builders use these strict readers when a template shape is mandatory.
Tolerant reuse of optional existing-dashboard layout data remains in
:mod:`sensors.dashboard.thingsboard.thingsboard_dashboard_helpers`.
"""

from __future__ import annotations

from typing import Any

from common.io.json_helpers import required_json_container as _required_json_container


def first_widget_payload(configuration: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Return the first widget entry from a template dashboard configuration.

    Args:
        configuration: The ``configuration`` object from a ThingsBoard dashboard export.

    Returns:
        A ``(widget_id, widget_payload)`` pair for the first template widget.

    Raises:
        ValueError: If the configuration has no object-shaped ``widgets`` map or the first
            widget payload is not object-shaped.
    """
    widgets = _required_json_container(
        configuration.get("widgets"),
        "widgets",
        dict,
        error_message="Template dashboard has no widgets",
    )
    if not widgets:
        raise ValueError("Template dashboard has no widgets")
    widget_id = next(iter(widgets))
    widget = _required_json_container(
        widgets[widget_id],
        "widget",
        dict,
        error_message="Template widget is not an object",
    )
    return widget_id, widget


def first_layout_payload(configuration: dict[str, Any], widget_id: str) -> dict[str, Any]:
    """Return the layout metadata corresponding to a template widget.

    Args:
        configuration: The ``configuration`` object from a ThingsBoard dashboard export.
        widget_id: Widget ID whose layout cell should be returned.

    Returns:
        The layout cell associated with ``widget_id`` in the default main layout.

    Raises:
        ValueError: If any required layout segment is missing or the widget layout cell is not
            object-shaped.
    """
    states = _required_json_container(
        configuration.get("states"),
        "states",
        dict,
        error_message="Template dashboard has no states",
    )
    default_state = _required_json_container(
        states.get("default"),
        "default",
        dict,
        error_message="Template dashboard has no default state",
    )
    layouts = _required_json_container(
        default_state.get("layouts"),
        "layouts",
        dict,
        error_message="Template dashboard has no layouts",
    )
    main_layout = _required_json_container(
        layouts.get("main"),
        "main",
        dict,
        error_message="Template dashboard has no main layout",
    )
    widgets = _required_json_container(
        main_layout.get("widgets"),
        "widgets",
        dict,
        error_message="Template main layout has no widgets",
    )
    return _required_json_container(
        widgets.get(widget_id),
        widget_id,
        dict,
        error_message="Template layout for first widget is missing",
    )


def first_datasource(widget: dict[str, Any]) -> dict[str, Any]:
    """Return the first datasource definition from a template widget payload.

    Args:
        widget: Template widget payload.

    Returns:
        The first datasource object in the widget config.

    Raises:
        ValueError: If the widget config or datasource list is missing, or if the first
            datasource is not object-shaped.
    """
    datasources = widget_datasources(widget)
    if not datasources:
        raise ValueError("Template widget has no datasources")
    return _required_json_container(
        datasources[0],
        "datasource",
        dict,
        error_message="Template datasource is not an object",
    )


def widget_datasources(widget: dict[str, Any]) -> list[Any]:
    """Return the datasource list from a strict template widget payload.

    Args:
        widget: Template widget payload.

    Returns:
        The widget's datasource list, including an empty list when explicitly present.

    Raises:
        ValueError: If the widget config or datasource list is missing or has another shape.
    """
    config = _required_json_container(
        widget.get("config"),
        "config",
        dict,
        error_message="Template widget config is missing",
    )
    return _required_json_container(
        config.get("datasources"),
        "datasources",
        list,
        error_message="Template widget has no datasources",
    )


def first_datakey(datasource: dict[str, Any]) -> dict[str, Any]:
    """Return the first telemetry data-key template from a datasource payload.

    Args:
        datasource: Template datasource payload.

    Returns:
        The first telemetry data-key object.

    Raises:
        ValueError: If the datasource has no list-shaped data keys or the first data key is not
            object-shaped.
    """
    data_keys = _required_json_container(
        datasource.get("dataKeys"),
        "dataKeys",
        list,
        error_message="Template datasource has no data keys",
    )
    if not data_keys:
        raise ValueError("Template datasource has no data keys")
    return _required_json_container(
        data_keys[0],
        "dataKey",
        dict,
        error_message="Template data key is not an object",
    )


__all__ = [
    "first_datakey",
    "first_datasource",
    "first_layout_payload",
    "first_widget_payload",
    "widget_datasources",
]
