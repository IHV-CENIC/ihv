"""Regression tests for the direct ThingsBoard variable-traversal owner."""

from __future__ import annotations

import pytest

from tests.support.thingsboard_test_support import collect_variable_inventory
from sensors.thingsboard import (
    thingsboard_variable_traversal,
)


def test_variable_traversal_collects_nested_dashboard_values() -> None:
    """Keep nested data-key and string collection on the dedicated traversal owner."""
    configuration = {
        "title": "Overview",
        "widgets": {
            "widget-1": {
                "config": {
                    "dataKeys": [
                        {"name": "temperature", "type": "timeseries"},
                        {"name": "latitude", "type": "attribute"},
                        {"name": "", "type": "function"},
                    ],
                    "actions": [{"targetDashboardId": "dash-2"}],
                    "series": [{"additionalDataKeys": [{"name": "calc", "type": "function"}]}],
                }
            }
        },
    }

    references = thingsboard_variable_traversal.collect_configuration_references(configuration)
    assert references.data_keys == {
        "timeseries": ["temperature"],
        "attributes": ["latitude"],
        "functions": ["calc"],
    }
    assert references.widget_titles == ["Overview"]
    assert references.target_dashboard_ids == ["dash-2"]
    assert references.alias_ids == []
    assert thingsboard_variable_traversal.data_key_summary_bucket("unknown") == "timeseries"
    assert thingsboard_variable_traversal.unique_data_key_summary(
        {"timeseries": ["b", "a", "a"], "attributes": [], "functions": ["calc"]}
    ) == {"timeseries": ["a", "b"], "attributes": [], "functions": ["calc"]}


def test_inventory_resolves_empty_alias_ids_and_preserves_whitespace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Resolve raw string IDs before applying the non-empty alias-name policy."""

    inventory = collect_variable_inventory(
        monkeypatch,
        [
            {
                "configuration": {
                    "entityAliases": {"": {"alias": "Empty ID"}, "a": {"alias": " "}},
                    "widgets": [{"entityAliasId": "", "title": " "}, {"entityAliasId": "a"}],
                }
            }
        ],
    )
    summary = inventory["dashboards"][0]
    assert summary["referenced_aliases"] == [" ", "Empty ID"]
    assert summary["widget_titles"] == [" "]
