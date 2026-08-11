"""Strict template-payload extraction for generated ThingsBoard dashboards.

Generated dashboard builders import this module directly when they clone one
template widget, layout cell, datasource, and telemetry data key. Tolerant
readers for optional existing-dashboard layout data live in
:mod:`thingsboard_dashboard_helpers`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ChartWidgetTemplateParts:
    """Template sections required to render generated chart widgets.

    Attributes:
        widget: Widget payload to clone for each generated chart.
        layout: Layout-cell payload associated with the template widget.
        datasource: First datasource payload from the template widget.
        datakey: First data-key payload from the template datasource.
    """

    widget: dict[str, Any]
    layout: dict[str, Any]
    datasource: dict[str, Any]
    datakey: dict[str, Any]


def required_mapping(
    payload: dict[str, Any],
    key: str,
    message: str,
) -> dict[str, Any]:
    """Return one object-shaped child field or raise the caller-facing error.

    Args:
        payload: Parent JSON object being inspected.
        key: Field name expected to contain an object.
        message: Error message used when the field is missing or has another shape.

    Returns:
        The child object stored under ``key``.

    Raises:
        ValueError: If the child field is not object-shaped.
    """
    value = payload.get(key)
    if not isinstance(value, dict):
        raise ValueError(message)
    return value


def _required_list(
    payload: dict[str, Any],
    key: str,
    message: str,
) -> list[Any]:
    """Return one list-shaped child field or raise the caller-facing error.

    Args:
        payload: Parent JSON object being inspected.
        key: Field name expected to contain a list.
        message: Error message used when the field is missing or has another shape.

    Returns:
        The child list stored under ``key``.

    Raises:
        ValueError: If the child field is not list-shaped.
    """
    value = payload.get(key)
    if not isinstance(value, list):
        raise ValueError(message)
    return value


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
    widgets = required_mapping(configuration, "widgets", "Template dashboard has no widgets")
    if not widgets:
        raise ValueError("Template dashboard has no widgets")
    widget_id = next(iter(widgets))
    widget = widgets[widget_id]
    if not isinstance(widget, dict):
        raise ValueError("Template widget is not an object")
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
    states = required_mapping(configuration, "states", "Template dashboard has no states")
    default_state = required_mapping(
        states,
        "default",
        "Template dashboard has no default state",
    )
    layouts = required_mapping(
        default_state,
        "layouts",
        "Template dashboard has no layouts",
    )
    main_layout = required_mapping(
        layouts,
        "main",
        "Template dashboard has no main layout",
    )
    widgets = required_mapping(
        main_layout,
        "widgets",
        "Template main layout has no widgets",
    )
    layout = widgets.get(widget_id)
    if not isinstance(layout, dict):
        raise ValueError("Template layout for first widget is missing")
    return layout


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
    datasource = datasources[0]
    if not isinstance(datasource, dict):
        raise ValueError("Template datasource is not an object")
    return datasource


def widget_datasources(widget: dict[str, Any]) -> list[Any]:
    """Return the datasource list from a strict template widget payload.

    Args:
        widget: Template widget payload.

    Returns:
        The widget's datasource list, including an empty list when explicitly
        present in the template.

    Raises:
        ValueError: If the widget config or datasource list is missing or has
            another shape.
    """
    config = required_mapping(widget, "config", "Template widget config is missing")
    return _required_list(config, "datasources", "Template widget has no datasources")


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
    data_keys = _required_list(
        datasource,
        "dataKeys",
        "Template datasource has no data keys",
    )
    if not data_keys:
        raise ValueError("Template datasource has no data keys")
    data_key = data_keys[0]
    if not isinstance(data_key, dict):
        raise ValueError("Template data key is not an object")
    return data_key


def chart_widget_template_parts(
    configuration: dict[str, Any],
    *,
    type_full_fqn: str | None = None,
) -> ChartWidgetTemplateParts:
    """Return the first chart widget, layout cell, datasource, and data key.

    Generated dashboard scripts use these four payloads together when cloning a
    ThingsBoard chart template into many concrete widgets. Widgets without a
    datasource, such as dashboard controls, are skipped. Callers that require a
    particular ThingsBoard widget implementation can restrict selection by its
    full FQN.

    Args:
        configuration: ThingsBoard dashboard ``configuration`` object to inspect.
        type_full_fqn: Optional exact ``typeFullFqn`` value required on the selected
            widget.

    Returns:
        The first chart widget and its associated layout, datasource, and data key.

    Raises:
        ValueError: If the template dashboard does not expose the required widget,
            layout, datasource, or data-key payload.
    """
    widgets = required_mapping(
        configuration,
        "widgets",
        "Template dashboard has no widgets",
    )
    for widget_id, widget in widgets.items():
        if not isinstance(widget, dict) or (
            type_full_fqn is not None and widget.get("typeFullFqn") != type_full_fqn
        ):
            continue
        try:
            datasource = first_datasource(widget)
            datakey = first_datakey(datasource)
        except ValueError:
            continue
        return ChartWidgetTemplateParts(
            widget=widget,
            layout=first_layout_payload(configuration, widget_id),
            datasource=datasource,
            datakey=datakey,
        )
    required_type = f" with type {type_full_fqn!r}" if type_full_fqn is not None else ""
    raise ValueError(f"Template dashboard has no chart widget{required_type} with a data key")


__all__ = [
    "ChartWidgetTemplateParts",
    "chart_widget_template_parts",
    "first_datakey",
    "first_datasource",
    "first_layout_payload",
    "first_widget_payload",
    "required_mapping",
    "widget_datasources",
]
