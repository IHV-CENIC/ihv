"""Build stable soil-by-block ThingsBoard widget payloads.

This direct owner assigns deterministic widget IDs, merges supported device datasources, and
configures one chart per rendered vineyard block group. Existing-dashboard reconciliation and
layout placement remain with sibling owners.
"""

from __future__ import annotations

from typing import Any as _Any

from sensors.dashboard.thingsboard.thingsboard_dashboard_helpers import (
    widget_size_from_payload as _widget_size_from_payload,
)
from sensors.thingsboard.thingsboard_template_payloads import (
    widget_datasources as _widget_datasources,
)
from sensors.thingsboard.thingsboard_datasource_payloads import (
    retarget_datasource as _retarget_datasource,
)
from sensors.dashboard.thingsboard.thingsboard_widget_shells import (
    clone_widget_shell as _clone_widget_shell,
)
from sensors.dashboard.thingsboard.thingsboard_widget_shells import (
    stable_widget_id as _stable_widget_id,
)
from sensors.thingsboard.thingsboard_soil_block_entry_contract import (
    WidgetEntry as _WidgetEntry,
)
from sensors.thingsboard.thingsboard_soil_block_entry_discovery import (
    legend_prefix as _legend_prefix,
)
from common.io.json_helpers import required_json_container as _required_json_container


def widget_id_for_block(block: str) -> str:
    """Return the deterministic widget ID for one vineyard block group.

    Args:
        block: Canonical block or rendered group name.

    Returns:
        A stable ThingsBoard widget identifier.
    """

    return _stable_widget_id("soil-sensors-by-block", block)


def merged_datasources(entries: list[_WidgetEntry]) -> list[dict[str, _Any]]:
    """Merge source datasources for a block into one labeled datasource list.

    Args:
        entries: Standard and quad soil-widget entries rendered in one group.

    Returns:
        Cloned datasources with canonical device legend prefixes.

    Raises:
        ValueError: If an entry's widget lacks a strict datasource-list shape.
    """

    datasources: list[dict[str, _Any]] = []
    for entry in entries:
        prefix = _legend_prefix(entry)
        for datasource in _widget_datasources(entry.widget):
            if not isinstance(datasource, dict):
                continue
            datasources.append(
                _retarget_datasource(
                    datasource,
                    name=prefix,
                    prefix_data_key_labels=True,
                )
            )
    return datasources


def configured_widget(
    group_name: str,
    entries: list[_WidgetEntry],
    *,
    widget_id: str,
    existing_widget: dict[str, _Any] | None,
    default_size: tuple[int, int],
) -> dict[str, _Any]:
    """Clone a template widget and combine all sensors for one rendered group.

    Args:
        group_name: Rendered block-group title for the generated widget.
        entries: Template widget entries that should be merged into the group.
        widget_id: Deterministic ID to assign to the generated widget.
        existing_widget: Existing dashboard widget used to preserve custom dimensions.
        default_size: Generator-specific ``(width, height)`` fallback.

    Returns:
        A generated ThingsBoard widget payload for ``group_name``.

    Raises:
        ValueError: If the template widget has no object-shaped ``config`` payload.
    """

    size_x, size_y = _widget_size_from_payload(existing_widget) or default_size
    widget = _clone_widget_shell(
        entries[0].widget,
        widget_id=widget_id,
        widget_size=(size_x, size_y),
    )

    config = _required_json_container(
        widget.get("config"),
        "config",
        dict,
        error_message=f"Widget {entries[0].widget_id} is missing config",
    )
    config["title"] = group_name if group_name != "UNASSIGNED" else "Unassigned"
    config["datasources"] = merged_datasources(entries)
    return widget


__all__ = ["configured_widget", "merged_datasources", "widget_id_for_block"]
