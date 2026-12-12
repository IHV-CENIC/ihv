"""ThingsBoard variable inventory summary and Markdown rendering regressions."""

from __future__ import annotations

import pytest

from tests.support.thingsboard_test_support import collect_variable_inventory
from sensors.thingsboard import (
    thingsboard_variable_markdown,
)


def test_render_thingsboard_markdown_includes_aliases_and_target_titles() -> None:
    """Render linked dashboard titles and alias details for review-friendly output."""

    inventory = {
        "base_url": "https://thingsboard.example.invalid",
        "auth_mode": "token",
        "dashboard_count": 2,
        "global_values": {
            "aliases": ["Soil Alias"],
            "timeseries": ["data_temp"],
            "attributes": ["latitude"],
            "functions": ["calc"],
        },
        "dashboards": [
            {
                "title": "Sensors Map",
                "id": "dash-1",
                "toolbar": {"showTitle": True},
                "aliases": [
                    {
                        "id": "alias-1",
                        "alias": "Soil Alias",
                        "filter_type": "singleEntity",
                        "entity_type": "DEVICE",
                        "entity_id": "device-1",
                    }
                ],
                "filters": ["block"],
                "referenced_aliases": ["Soil Alias"],
                "data_keys": {
                    "timeseries": ["data_temp"],
                    "attributes": ["latitude"],
                    "functions": ["calc"],
                },
                "widget_titles": ["Overview"],
                "target_dashboard_ids": ["dash-2"],
            },
            {
                "title": "Water Sensors",
                "id": "dash-2",
                "toolbar": {},
                "aliases": [],
                "filters": [],
                "referenced_aliases": [],
                "data_keys": {"timeseries": [], "attributes": [], "functions": []},
                "widget_titles": [],
                "target_dashboard_ids": [],
            },
        ],
    }

    rendered = thingsboard_variable_markdown.render_markdown(inventory)

    assert "# ThingsBoard Variables" in rendered
    assert "- Entity aliases: `Soil Alias`" in rendered
    assert "- Widget titles: `Overview`" in rendered
    assert "- Target dashboard IDs: `Water Sensors` (`dash-2`)" in rendered
    assert (
        "- `Soil Alias`: filter=`singleEntity`, entity_type=`DEVICE`, entity_id=`device-1`"
    ) in rendered


def test_thingsboard_inventory_requires_canonical_title_and_alias_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ignore removed ThingsBoard dashboard field aliases when summarizing inventory."""

    alias_payload = {
        "alias-1": {
            "alias": "Soil Alias",
            "filter": {
                "type": "singleEntity",
                "singleEntity": {"entityType": "DEVICE", "id": "device-1"},
            },
        }
    }

    canonical_inventory = collect_variable_inventory(
        monkeypatch,
        [
            {
                "title": "Sensors Map",
                "configuration": {
                    "entityAliases": alias_payload,
                    "widgets": [{"entityAliasId": "alias-1"}],
                },
            }
        ],
    )
    name_only_inventory = collect_variable_inventory(
        monkeypatch,
        [
            {
                "name": "Name Only Sensors Map",
                "configuration": {
                    "entityAliases": alias_payload,
                    "widgets": [{"dsEntityAliasId": "alias-1"}],
                },
            }
        ],
    )
    canonical_summary = canonical_inventory["dashboards"][0]
    name_only_summary = name_only_inventory["dashboards"][0]

    assert canonical_summary["title"] == "Sensors Map"
    assert canonical_summary["referenced_aliases"] == ["Soil Alias"]
    assert name_only_summary["title"] is None
    assert name_only_summary["referenced_aliases"] == []
