"""Build deterministic generated ThingsBoard widget shells and layout cells."""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TimeseriesWidgetParts:
    """Mutable sections returned after cloning a generated timeseries widget.

    Attributes:
        widget: Cloned widget payload with generated ID and dimensions applied.
        config: The widget's object-shaped ``config`` payload.
    """

    widget: dict[str, Any]
    config: dict[str, Any]


def stable_widget_id(*parts: str) -> str:
    """Return a deterministic ThingsBoard widget UUID for generated dashboards.

    Args:
        parts: Name segments appended after the repository ``ihv`` namespace prefix.

    Returns:
        A UUID5 string derived from ``ihv-`` plus the joined name segments.
    """
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, "ihv-" + "-".join(parts)))


def clone_widget_shell(
    template: dict[str, Any],
    *,
    widget_id: str,
    widget_size: tuple[int, int],
    row: int | None = None,
    col: int | None = None,
) -> dict[str, Any]:
    """Clone a ThingsBoard widget shell and apply generated placement metadata.

    Args:
        template: Widget payload to clone.
        widget_id: Deterministic widget ID to write.
        widget_size: ``(sizeX, sizeY)`` dimensions to write.
        row: Optional grid row to write when the generated widget is positioned inline.
        col: Optional grid column to write when the generated widget is positioned inline.

    Returns:
        A cloned widget payload with generated ID and dimensions applied.
    """
    widget = copy.deepcopy(template)
    size_x, size_y = widget_size
    widget["sizeX"] = size_x
    widget["sizeY"] = size_y
    widget["id"] = widget_id
    if row is not None:
        widget["row"] = row
    if col is not None:
        widget["col"] = col
    return widget


def clone_layout_cell(
    template: dict[str, Any],
    *,
    widget_size: tuple[int, int],
    row: int,
    col: int,
) -> dict[str, Any]:
    """Clone a ThingsBoard layout cell and apply generated grid placement.

    Args:
        template: Layout-cell payload to clone.
        widget_size: ``(sizeX, sizeY)`` dimensions to write.
        row: Grid row to write.
        col: Grid column to write.

    Returns:
        A cloned layout-cell payload with generated size and position fields applied.
    """
    layout = copy.deepcopy(template)
    size_x, size_y = widget_size
    layout.update(
        {
            "sizeX": size_x,
            "sizeY": size_y,
            "mobileHeight": None,
            "row": row,
            "col": col,
        }
    )
    return layout


def configure_timeseries_widget_settings(
    config: dict[str, Any],
    *,
    y_axis_label: str,
) -> None:
    """Apply the shared legend and y-axis settings used by generated chart widgets.

    Args:
        config: Widget ``config`` object to mutate in place.
        y_axis_label: Label to write to the y-axis settings when that section exists.

    Returns:
        ``None``. The widget config is updated in place when matching settings exist.
    """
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


def clone_timeseries_widget_shell(
    template: dict[str, Any],
    *,
    widget_id: str,
    widget_size: tuple[int, int],
    y_axis_label: str,
    row: int | None = None,
    col: int | None = None,
) -> TimeseriesWidgetParts:
    """Clone a generated timeseries widget and return its mutable config.

    Args:
        template: Widget payload to clone.
        widget_id: Deterministic widget ID to write.
        widget_size: ``(sizeX, sizeY)`` dimensions to write.
        y_axis_label: Label to apply to the generated chart's y-axis settings.
        row: Optional grid row to write when the generated widget is positioned inline.
        col: Optional grid column to write when the generated widget is positioned inline.

    Returns:
        The cloned widget and its object-shaped config payload.

    Raises:
        ValueError: If the cloned template widget has no object-shaped ``config`` payload.
    """
    widget = clone_widget_shell(
        template,
        widget_id=widget_id,
        widget_size=widget_size,
        row=row,
        col=col,
    )
    config = widget.get("config")
    if not isinstance(config, dict):
        raise ValueError("Template widget config is missing")
    configure_timeseries_widget_settings(config, y_axis_label=y_axis_label)
    return TimeseriesWidgetParts(widget=widget, config=config)


__all__ = [
    "TimeseriesWidgetParts",
    "clone_layout_cell",
    "clone_timeseries_widget_shell",
    "clone_widget_shell",
    "configure_timeseries_widget_settings",
    "stable_widget_id",
]
