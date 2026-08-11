"""Widget ID and datasource assembly helpers for soil-by-block dashboards."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_datasource_helpers import (
    retarget_datasource,
    stable_widget_id,
)
from dashboard.thingsboard.thingsboard_dashboard_templates import widget_datasources
from dashboard.thingsboard.thingsboard_soil_block_entry_contract import WidgetEntry
from dashboard.thingsboard.thingsboard_soil_block_entry_discovery import (
    legend_prefix,
)


def widget_id_for_block(block: str) -> str:
    """Return a deterministic widget ID for one vineyard block."""
    return stable_widget_id("soil-sensors-by-block", block)


def merged_datasources(entries: list[WidgetEntry]) -> list[dict[str, Any]]:
    """Merge source datasources for a block into one labeled datasource list.

    Args:
        entries: Standard and quad soil-widget entries rendered in one group.

    Returns:
        Cloned datasources with canonical device legend prefixes.

    Raises:
        ValueError: If an entry's widget lacks a strict datasource-list shape.
    """
    datasources: list[dict[str, Any]] = []
    for entry in entries:
        prefix = legend_prefix(entry)
        for datasource in widget_datasources(entry.widget):
            if not isinstance(datasource, dict):
                continue
            datasources.append(
                retarget_datasource(
                    datasource,
                    name=prefix,
                    prefix_data_key_labels=True,
                )
            )
    return datasources
