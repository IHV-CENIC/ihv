"""Complete redacted ThingsBoard variable inventories from isolated dashboard reads."""

from __future__ import annotations

import pytest

from tests.support.thingsboard_test_support import collect_variable_inventory


def test_complete_inventory_collects_stable_global_alias_and_data_key_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deduplicate fleet values without changing canonical data-key buckets."""
    definitions = [
        {
            "id": "first",
            "title": "First",
            "configuration": {
                "entityAliases": {"one": {"alias": "Weather"}, "two": {"alias": "Soil"}},
                "widgets": [
                    {
                        "dataKeys": [
                            {"name": "temperature", "type": "timeseries"},
                            {"name": "humidity", "type": "timeseries"},
                            {"name": "latitude", "type": "attribute"},
                            {"name": "dew_point", "type": "function"},
                        ]
                    }
                ],
            },
        },
        {
            "id": "second",
            "title": "Second",
            "configuration": {
                "entityAliases": {"one": {"alias": "Soil"}, "two": {"alias": None}},
                "widgets": [
                    {
                        "dataKeys": [
                            {"name": "humidity", "type": "timeseries"},
                            {"name": "soil_moisture", "type": "timeseries"},
                            {"name": "dew_point", "type": "function"},
                        ]
                    }
                ],
            },
        },
    ]
    definitions[0]["accessToken"] = "fixture-secret"
    inventory = collect_variable_inventory(monkeypatch, definitions)
    assert inventory["dashboard_count"] == 2
    assert [dashboard["id"] for dashboard in inventory["dashboards"]] == ["first", "second"]
    assert inventory["global_values"] == {
        "aliases": ["Soil", "Weather"],
        "timeseries": ["humidity", "soil_moisture", "temperature"],
        "attributes": ["latitude"],
        "functions": ["dew_point"],
    }
    assert "has_refresh_token" in inventory
    assert "fixture-secret" not in str(inventory)
