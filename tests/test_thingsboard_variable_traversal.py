"""Regression tests for the direct ThingsBoard variable-traversal owner."""

from __future__ import annotations

from dashboard.thingsboard import (
    thingsboard_variable_summary,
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

    assert list(thingsboard_variable_traversal.iter_data_key_items(configuration)) == [
        {"name": "temperature", "type": "timeseries"},
        {"name": "latitude", "type": "attribute"},
        {"name": "", "type": "function"},
        {"name": "calc", "type": "function"},
    ]
    assert thingsboard_variable_traversal.collect_string_field_values(
        configuration,
        "targetDashboardId",
    ) == ["dash-2"]
    assert thingsboard_variable_traversal.data_key_summary_bucket("unknown") == "timeseries"
    assert thingsboard_variable_traversal.unique_data_key_summary(
        {"timeseries": ["b", "a", "a"], "attributes": [], "functions": ["calc"]}
    ) == {"timeseries": ["a", "b"], "attributes": [], "functions": ["calc"]}


def test_variable_summary_does_not_reexport_traversal_helpers() -> None:
    """Prevent the retired mixed summary/traversal surface from returning."""
    retired_names = {
        "DATA_KEY_COLLECTION_FIELDS",
        "DATA_KEY_SUMMARY_BUCKETS",
        "DATA_KEY_TYPE_BUCKET",
        "collect_string_field_values",
        "data_key_summary_bucket",
        "empty_data_key_summary",
        "iter_data_key_items",
        "iter_json_objects",
        "iter_string_field_values",
        "unique_data_key_summary",
        "unique_strings",
    }

    assert not retired_names.intersection(thingsboard_variable_summary.__dict__)
