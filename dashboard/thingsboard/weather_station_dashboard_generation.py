"""Compose the complete ATMOS 41 ThingsBoard dashboard from a live export.

Widget content and display-unit policy live in
:mod:`dashboard.thingsboard.weather_station_dashboard_widgets`. This module owns export
validation, the global time window, saved-layout preservation, and command-line JSON output.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from dashboard.thingsboard.weather_station_dashboard_widgets import (
    ORIENTATION_WIDGET_ID as _ORIENTATION_WIDGET_ID,
    PRESSURE_HUMIDITY_WIDGET_ID as _PRESSURE_HUMIDITY_WIDGET_ID,
    RAINFALL_WIDGET_ID as _RAINFALL_WIDGET_ID,
    RAIN_LIGHTNING_WIDGET_ID as _RAIN_LIGHTNING_WIDGET_ID,
    UV_WIDGET_ID as _UV_WIDGET_ID,
    WEATHER_WIDGET_ID as _WEATHER_WIDGET_ID,
    WIND_COMPONENTS_WIDGET_ID as _WIND_COMPONENTS_WIDGET_ID,
    WIND_WIDGET_ID as _WIND_WIDGET_ID,
    build_weather_station_widgets as _build_weather_station_widgets,
)


_DEFAULT_PLACEMENTS = {
    _WEATHER_WIDGET_ID: (12, 12, 0, 0),
    _WIND_WIDGET_ID: (6, 12, 0, 12),
    _WIND_COMPONENTS_WIDGET_ID: (6, 12, 0, 18),
    _PRESSURE_HUMIDITY_WIDGET_ID: (12, 12, 12, 0),
    _RAINFALL_WIDGET_ID: (6, 12, 12, 12),
    _RAIN_LIGHTNING_WIDGET_ID: (6, 6, 12, 18),
    _ORIENTATION_WIDGET_ID: (6, 6, 18, 18),
    _UV_WIDGET_ID: (24, 8, 30, 0),
}


def _widget(payload: dict[str, Any], widget_id: str) -> dict[str, Any]:
    """Return one known template widget before generating any replacement content.

    Args:
        payload: Mutable detached ThingsBoard dashboard export.
        widget_id: Stable ID of the required template widget.

    Returns:
        The object-shaped widget payload stored under ``widget_id``.

    Raises:
        ValueError: If the export has no widget map or does not contain the requested widget.
    """

    configuration = payload.get("configuration")
    if not isinstance(configuration, dict) or not isinstance(
        configuration.get("widgets"), dict
    ):
        raise ValueError("Dashboard export has no object-shaped configuration.widgets")
    widget = configuration["widgets"].get(widget_id)
    if not isinstance(widget, dict):
        raise ValueError(f"Dashboard export has no weather widget {widget_id}")
    return widget


def _configure_unaggregated_dashboard_timewindow(payload: dict[str, Any]) -> None:
    """Keep interval measurements intact in the default global time window.

    Args:
        payload: Mutable detached ThingsBoard dashboard export.

    Returns:
        ``None``. The global aggregation mode and record limit are updated in place.

    Raises:
        ValueError: If the export has no object-shaped configuration, time window, or
            aggregation section.
    """

    configuration = payload.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("Dashboard export has no object-shaped configuration")
    timewindow = configuration.get("timewindow")
    if not isinstance(timewindow, dict):
        raise ValueError("Dashboard export has no object-shaped global time window")
    aggregation = timewindow.get("aggregation")
    if not isinstance(aggregation, dict):
        raise ValueError("Dashboard global time window has no object-shaped aggregation")
    aggregation["type"] = "NONE"
    aggregation["limit"] = 25000


def _layout(size_x: int, size_y: int, row: int, col: int) -> dict[str, Any]:
    """Build one default dashboard-grid layout cell.

    Args:
        size_x: Widget width in ThingsBoard grid units.
        size_y: Widget height in ThingsBoard grid units.
        row: Zero-based grid row.
        col: Zero-based grid column.

    Returns:
        A main-layout cell with no mobile-height override.
    """

    return {"sizeX": size_x, "sizeY": size_y, "mobileHeight": None, "row": row, "col": col}


def _preserved_layouts(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Use saved dashboard coordinates and default only widgets absent from the source.

    Args:
        payload: Mutable detached ThingsBoard dashboard export.

    Returns:
        Detached layout cells for every generated weather widget.

    Raises:
        ValueError: If the export has no object-shaped configuration or default main widget
            layout.
    """

    configuration = payload.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("Dashboard export has no object-shaped configuration")
    try:
        source_layouts = configuration["states"]["default"]["layouts"]["main"]["widgets"]
    except KeyError as error:
        raise ValueError("Dashboard export has no default main widget layout") from error
    if not isinstance(source_layouts, dict):
        raise ValueError("Dashboard export main widget layout is not an object")
    return {
        widget_id: copy.deepcopy(source_layouts.get(widget_id))
        if isinstance(source_layouts.get(widget_id), dict)
        else _layout(*default)
        for widget_id, default in _DEFAULT_PLACEMENTS.items()
    }


def _place_widget(
    widget: dict[str, Any],
    *,
    widget_id: str,
    layout: dict[str, Any],
) -> dict[str, Any]:
    """Give a widget its unique ThingsBoard identity and grid placement.

    Args:
        widget: Mutable detached widget payload.
        widget_id: Stable ThingsBoard widget ID.
        layout: Saved or default main-layout cell.

    Returns:
        The same widget payload after its identity and layout fields are updated.
    """

    widget["id"] = widget_id
    widget.update(copy.deepcopy(layout))
    return widget


def build_weather_station_dashboard(source: dict[str, Any]) -> dict[str, Any]:
    """Build the full ATMOS 41 dashboard using a live export as its visual template.

    Args:
        source: ThingsBoard dashboard export containing the canonical weather and wind widget
            templates plus the user-owned main layout.

    Returns:
        A detached dashboard payload with the eight generated Weather Station widgets.

    Raises:
        ValueError: If the export lacks a required widget, configuration section, time window,
            widget layout, datasource, data key, chart axis, or rainfall legend.
    """

    payload = copy.deepcopy(source)
    _configure_unaggregated_dashboard_timewindow(payload)
    widgets = _build_weather_station_widgets(
        _widget(payload, _WEATHER_WIDGET_ID),
        _widget(payload, _WIND_WIDGET_ID),
    )
    layouts = _preserved_layouts(payload)
    for widget_id, layout in layouts.items():
        _place_widget(
            widgets[widget_id],
            widget_id=widget_id,
            layout=layout,
        )

    configuration = payload["configuration"]
    configuration["widgets"] = widgets
    main_layout = configuration["states"]["default"]["layouts"]["main"]
    main_layout["widgets"] = copy.deepcopy(layouts)
    return payload


def main() -> None:
    """Write a generated Weather Station export from a source dashboard JSON file.

    The command reads ``--source``, validates that it contains a JSON object, and writes the
    deterministic generated payload to ``--output``. Invalid source JSON propagates as an
    exception and produces a nonzero process exit.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = json.loads(args.source.read_text(encoding="utf-8"))
    if not isinstance(source, dict):
        raise ValueError("Dashboard source JSON must be an object")
    args.output.write_text(
        json.dumps(build_weather_station_dashboard(source), indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
