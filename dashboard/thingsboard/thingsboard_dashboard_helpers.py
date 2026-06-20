"""Shared helpers for reading ThingsBoard dashboard export structures.

The dashboard generator CLIs use this module to extract template widgets,
datasources, data keys, and layout cells from ThingsBoard JSON exports while
keeping validation errors consistent across generator families.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DEFAULT_WIDGET_SIZE = (14, 10)


@dataclass(frozen=True)
class DashboardLayoutSections:
    """Mutable layout sections required when rewriting a generated dashboard export.

    Attributes:
        default_state: The dashboard's ``configuration.states.default`` object.
        main_layout: The default state's ``layouts.main`` object.
    """

    default_state: dict[str, Any]
    main_layout: dict[str, Any]


def _required_mapping(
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


def dashboard_layout_sections(
    configuration: dict[str, Any],
    *,
    error_prefix: str,
) -> DashboardLayoutSections:
    """Return required default-state and main-layout sections from a configuration.

    Generated dashboard scripts use this when replacing the widget map and main layout
    after cloning a ThingsBoard template export.

    Args:
        configuration: ThingsBoard dashboard ``configuration`` object to inspect.
        error_prefix: Prefix used in caller-facing ``ValueError`` messages.

    Returns:
        The mutable default-state and main-layout objects from ``configuration``.

    Raises:
        ValueError: If any required state or layout section is missing or not object-shaped.
    """
    states = _required_mapping(
        configuration,
        "states",
        f"{error_prefix} states are missing",
    )
    default_state = _required_mapping(
        states,
        "default",
        f"{error_prefix} default state is missing",
    )
    layouts = _required_mapping(
        default_state,
        "layouts",
        f"{error_prefix} layouts are missing",
    )
    main_layout = _required_mapping(
        layouts,
        "main",
        f"{error_prefix} main layout is missing",
    )
    return DashboardLayoutSections(default_state=default_state, main_layout=main_layout)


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


def telemetry_devices(telemetry_inventory: dict[str, Any]) -> list[dict[str, Any]]:
    """Return object-shaped device records from a ThingsBoard telemetry inventory.

    Args:
        telemetry_inventory: Export produced by the ThingsBoard telemetry-key inventory.

    Returns:
        Device records in inventory order. Malformed non-object entries are skipped.

    Raises:
        ValueError: If the inventory does not contain a list-shaped ``devices`` field.
    """
    devices = telemetry_inventory.get("devices")
    if not isinstance(devices, list):
        raise ValueError("Telemetry inventory devices are missing")
    return [device for device in devices if isinstance(device, dict)]


def telemetry_device_names_by_id(
    telemetry_inventory: dict[str, Any],
) -> dict[str, str]:
    """Build a device-id to device-name lookup from a telemetry inventory.

    Args:
        telemetry_inventory: Export produced by the ThingsBoard telemetry-key inventory.

    Returns:
        Device names keyed by device ID.
    """
    result: dict[str, str] = {}
    for device in telemetry_devices(telemetry_inventory):
        device_id = device.get("id")
        device_name = device.get("name")
        if isinstance(device_id, str) and isinstance(device_name, str):
            result[device_id] = device_name
    return result


def telemetry_devices_by_name(
    telemetry_inventory: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Build a device-name to telemetry-device lookup from a telemetry inventory.

    Args:
        telemetry_inventory: Export produced by the ThingsBoard telemetry-key inventory.

    Returns:
        Object-shaped telemetry device records keyed by non-empty device name.
    """
    result: dict[str, dict[str, Any]] = {}
    for device in telemetry_devices(telemetry_inventory):
        device_name = device.get("name")
        if isinstance(device_name, str) and device_name:
            result[device_name] = device
    return result


def telemetry_key_names(device: dict[str, Any]) -> set[str] | None:
    """Return normalized timeseries key names from one telemetry-device record.

    Args:
        device: Device record from a ThingsBoard telemetry-key inventory.

    Returns:
        Non-empty string keys as a set, or ``None`` when ``timeseries_keys`` is not
        list-shaped.
    """
    timeseries_keys = device.get("timeseries_keys")
    if not isinstance(timeseries_keys, list):
        return None
    return {key for key in timeseries_keys if isinstance(key, str) and key}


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


def first_widget_payload(configuration: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Return the first widget entry from a template dashboard configuration.

    Args:
        configuration: The ``configuration`` object from a ThingsBoard dashboard export.

    Returns:
        A ``(widget_id, widget_payload)`` pair for the first template widget.

    Raises:
        ValueError: If the configuration has no object-shaped ``widgets`` map or the
            first widget payload is not object-shaped.
    """
    widgets = _required_mapping(configuration, "widgets", "Template dashboard has no widgets")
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
        ValueError: If any required layout segment is missing or the widget layout cell
            is not object-shaped.
    """
    states = _required_mapping(configuration, "states", "Template dashboard has no states")
    default_state = _required_mapping(
        states,
        "default",
        "Template dashboard has no default state",
    )
    layouts = _required_mapping(
        default_state,
        "layouts",
        "Template dashboard has no layouts",
    )
    main_layout = _required_mapping(
        layouts,
        "main",
        "Template dashboard has no main layout",
    )
    widgets = _required_mapping(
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
    config = _required_mapping(widget, "config", "Template widget config is missing")
    datasources = _required_list(config, "datasources", "Template widget has no datasources")
    if not datasources:
        raise ValueError("Template widget has no datasources")
    datasource = datasources[0]
    if not isinstance(datasource, dict):
        raise ValueError("Template datasource is not an object")
    return datasource


def first_datakey(datasource: dict[str, Any]) -> dict[str, Any]:
    """Return the first telemetry data-key template from a datasource payload.

    Args:
        datasource: Template datasource payload.

    Returns:
        The first telemetry data-key object.

    Raises:
        ValueError: If the datasource has no list-shaped data keys or the first data key
            is not object-shaped.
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
