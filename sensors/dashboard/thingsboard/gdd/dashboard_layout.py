"""Build stable main-layout cells for the generated GDD dashboard."""

from __future__ import annotations

from typing import Any

from sensors.dashboard.thingsboard.gdd.dashboard_widgets import (
    GDD_WIDGET_ID,
    GDD_YEAR_SELECTOR_WIDGET_ID,
    MULTI_YEAR_WIDGET_ID,
    TEMPERATURE_WIDGET_ID,
    TEMPERATURE_YEAR_SELECTOR_WIDGET_ID,
)
from sensors.dashboard.thingsboard.thingsboard_widget_shells import clone_layout_cell


def build_gdd_dashboard_layout(
    template: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Build matching main-layout cells for every generated GDD widget.

    Args:
        template: ThingsBoard main-layout cell template to clone.

    Returns:
        Layout cells keyed by the stable generated widget IDs.
    """

    return {
        GDD_WIDGET_ID: clone_layout_cell(
            template,
            widget_size=(24, 14),
            row=0,
            col=0,
        ),
        GDD_YEAR_SELECTOR_WIDGET_ID: {
            "sizeX": 7,
            "sizeY": 2,
            "mobileHeight": None,
            "row": 0,
            "col": 17,
        },
        TEMPERATURE_WIDGET_ID: clone_layout_cell(
            template,
            widget_size=(24, 10),
            row=14,
            col=0,
        ),
        TEMPERATURE_YEAR_SELECTOR_WIDGET_ID: {
            "sizeX": 7,
            "sizeY": 2,
            "mobileHeight": None,
            "row": 14,
            "col": 17,
        },
        MULTI_YEAR_WIDGET_ID: clone_layout_cell(
            template,
            widget_size=(24, 13),
            row=24,
            col=0,
        ),
    }


__all__ = ["build_gdd_dashboard_layout"]
