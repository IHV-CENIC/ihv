#!/usr/bin/env python3
"""Collect complete redacted ThingsBoard variable inventories.

Dashboard redaction and fleet aggregation stay private. Shared configuration traversal,
Markdown rendering, authentication, and HTTP readers retain their direct owners."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from sensors.inventory.inventory_command import (
    add_inventory_config_argument as _add_inventory_config_argument,
)
from sensors.inventory.inventory_command import (
    build_variable_inventory_command as _build_variable_inventory_command,
)
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session as _load_authenticated_session,
)
from sensors.thingsboard.thingsboard_entities import (
    entity_id_from_item as _entity_id_from_item,
)
from sensors.dashboard.thingsboard.thingsboard_dashboards import (
    fetch_dashboard as _fetch_dashboard,
)
from sensors.dashboard.thingsboard.thingsboard_dashboards import (
    fetch_all_dashboards as _fetch_all_dashboards,
)
from sensors.thingsboard.thingsboard_variable_markdown import render_markdown
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


from sensors.thingsboard.thingsboard_variable_traversal import (
    collect_configuration_references as _collect_configuration_references,
)
from common.values.text_values import (
    sorted_unique_nonempty_strings as _sorted_unique_nonempty_strings,
)
from sensors.thingsboard.thingsboard_variable_traversal import (
    DATA_KEY_SUMMARY_BUCKETS as _DATA_KEY_SUMMARY_BUCKETS,
)
from sensors.thingsboard.thingsboard_variable_traversal import (
    empty_data_key_summary as _empty_data_key_summary,
)
from sensors.thingsboard.thingsboard_variable_traversal import (
    unique_data_key_summary as _unique_data_key_summary,
)


def _summarize_aliases(configuration: dict[str, Any]) -> list[dict[str, Any]]:
    """Summarize the entity aliases declared in one dashboard configuration.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Returns:
        Redacted alias summaries in stable alias-ID order.
    """
    entity_aliases = configuration.get("entityAliases")
    if not isinstance(entity_aliases, dict):
        return []
    aliases: list[dict[str, Any]] = []
    for alias_id, payload in sorted(entity_aliases.items()):
        if not isinstance(payload, dict):
            continue
        filter_payload = payload.get("filter") or {}
        if not isinstance(filter_payload, dict):
            filter_payload = {}
        single_entity = filter_payload.get("singleEntity") or {}
        if not isinstance(single_entity, dict):
            single_entity = {}
        aliases.append(
            {
                "id": alias_id,
                "alias": payload.get("alias"),
                "filter_type": filter_payload.get("type"),
                "entity_type": single_entity.get("entityType"),
                "entity_id": single_entity.get("id"),
            }
        )
    return aliases


def _summarize_filters(configuration: dict[str, Any]) -> list[str]:
    """Return the sorted filter identifiers declared by a dashboard.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Returns:
        Filter identifiers in stable sorted order.
    """
    filters = configuration.get("filters")
    if not isinstance(filters, dict):
        return []
    return sorted(filters.keys())


def _referenced_alias_names(
    alias_ids: list[str],
    aliases: list[dict[str, Any]],
) -> list[str]:
    """Collect alias names actually referenced throughout a dashboard configuration.

    Args:
        alias_ids: Referenced IDs collected from the configuration.
        aliases: Redacted alias summaries returned by :func:`_summarize_aliases`.

    Returns:
        Distinct referenced alias names in stable sorted order.
    """
    alias_names_by_id = {
        alias["id"]: alias["alias"]
        for alias in aliases
        if isinstance(alias.get("id"), str) and isinstance(alias.get("alias"), str)
    }
    referenced: list[str] = []
    for alias_id in alias_ids:
        alias_name = alias_names_by_id.get(alias_id)
        if alias_name:
            referenced.append(alias_name)
    return _sorted_unique_nonempty_strings(referenced)


def _summarize_toolbar_settings(configuration: dict[str, Any]) -> dict[str, Any]:
    """Retain the toolbar settings relevant to manual review.

    Args:
        configuration: Dashboard configuration payload to inspect.

    Returns:
        Present review-relevant toolbar settings, or an empty mapping when absent.
    """
    settings = configuration.get("settings")
    if not isinstance(settings, dict):
        return {}
    keep_keys = [
        "stateControllerId",
        "showTitle",
        "showDashboardsSelect",
        "showEntitiesSelect",
        "showDashboardTimewindow",
        "showDashboardExport",
        "toolbarAlwaysOpen",
    ]
    return {key: settings.get(key) for key in keep_keys if key in settings}


def _summarize_dashboard(definition: dict[str, Any]) -> dict[str, Any]:
    """Build the redacted summary for one ThingsBoard dashboard definition.

    Args:
        definition: Full dashboard definition returned by ThingsBoard.

    Returns:
        Dashboard metadata, aliases, references, and data keys safe for inventory output.
    """
    configuration = definition.get("configuration")
    if not isinstance(configuration, dict):
        configuration = {}
    aliases = _summarize_aliases(configuration)
    references = _collect_configuration_references(configuration)
    return {
        "title": definition.get("title"),
        "id": _entity_id_from_item(definition),
        "toolbar": _summarize_toolbar_settings(configuration),
        "aliases": aliases,
        "filters": _summarize_filters(configuration),
        "referenced_aliases": _referenced_alias_names(references.alias_ids, aliases),
        "data_keys": references.data_keys,
        "widget_titles": references.widget_titles,
        "target_dashboard_ids": references.target_dashboard_ids,
    }


def _collect_global_values(dashboards: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Build stable fleet aliases and data-key buckets from private redacted summaries."""
    alias_names: list[str] = []
    for dashboard in dashboards:
        for alias in dashboard.get("aliases") or []:
            alias_name = alias.get("alias")
            if isinstance(alias_name, str):
                alias_names.append(alias_name)
    aliases = _sorted_unique_nonempty_strings(alias_names)
    collected = _empty_data_key_summary()
    for dashboard in dashboards:
        data_keys = dashboard.get("data_keys") or {}
        for bucket in _DATA_KEY_SUMMARY_BUCKETS:
            collected[bucket].extend(data_keys.get(bucket) or [])
    return {"aliases": aliases, **_unique_data_key_summary(collected)}


def collect_inventory(config_path: Path, page_size: int) -> dict[str, Any]:
    """Collect the redacted ThingsBoard variables inventory payload.

    Args:
        config_path: Credentials configuration used to authenticate once.
        page_size: Number of dashboard summaries to request per tenant page.

    Returns:
        Redacted dashboard-variable summaries and their global values.

    Raises:
        ValueError: If a dashboard page does not provide a list-shaped ``data`` field.
    """
    session = _load_authenticated_session(config_path)
    dashboards = _fetch_all_dashboards(session, page_size=page_size)

    summaries: list[dict[str, Any]] = []
    for dashboard in dashboards:
        current_dashboard_id = _entity_id_from_item(dashboard)
        if not current_dashboard_id:
            continue
        definition = _fetch_dashboard(session, dashboard_id=current_dashboard_id)
        summaries.append(_summarize_dashboard(definition))

    return {
        "base_url": session.base_url,
        "auth_mode": session.auth_mode,
        "has_refresh_token": session.has_refresh_token,
        "dashboard_count": len(summaries),
        "global_values": _collect_global_values(summaries),
        "dashboards": summaries,
    }


_parser = argparse.ArgumentParser()
_add_inventory_config_argument(
    _parser,
    default=THINGSBOARD_CREDENTIALS_PATH,
)
_parser.add_argument("--page-size", default=100, type=int)
main = _build_variable_inventory_command(
    _parser,
    lambda args: collect_inventory(args.config, args.page_size),
    lambda inventory: render_markdown(inventory),
    failure_label="ThingsBoard variable probe",
)


__all__ = ["collect_inventory", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
