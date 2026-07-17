"""Widget ID and datasource assembly helpers for soil-by-block dashboards."""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_datasource_helpers import (
    retarget_datasource,
    stable_widget_id,
)
from dashboard.thingsboard.thingsboard_soil_block_entry_discovery import (
    WidgetEntry,
    legend_prefix,
)


def widget_id_for_block(block: str) -> str:
    """Return a deterministic widget ID for one vineyard block."""
    return stable_widget_id("soil-sensors-by-block", block)


def merged_datasources(entries: list[WidgetEntry]) -> list[dict[str, Any]]:
    """Merge all source datasources for a block into one widget datasource list."""
    datasources: list[dict[str, Any]] = []
    for entry in entries:
        config = entry.widget.get("config")
        if not isinstance(config, dict):
            raise ValueError(f"Widget {entry.widget_id} is missing config")
        source_datasources = config.get("datasources")
        if not isinstance(source_datasources, list):
            raise ValueError(f"Widget {entry.widget_id} datasources are missing")
        prefix = legend_prefix(entry)
        for datasource in source_datasources:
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
