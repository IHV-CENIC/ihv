"""Regression coverage for direct ThingsBoard variable inventory aggregation."""

from __future__ import annotations

from pathlib import Path

from dashboard.thingsboard import (
    thingsboard_variable_inventory,
    thingsboard_variable_summary,
)
from dashboard.thingsboard.thingsboard_variable_inventory import collect_global_values


REPO_ROOT = Path(__file__).resolve().parents[1]
VARIABLE_COMMAND = REPO_ROOT / "dashboard" / "thingsboard" / "thingsboard_variables.py"


def test_inventory_owner_collects_stable_global_alias_and_data_key_values() -> None:
    """Deduplicate fleet values without changing canonical data-key buckets."""
    dashboards = [
        {
            "aliases": [{"alias": "Weather"}, {"alias": "Soil"}],
            "data_keys": {
                "timeseries": ["temperature", "humidity"],
                "attributes": ["latitude"],
                "functions": ["dew_point"],
            },
        },
        {
            "aliases": [{"alias": "Soil"}, {"alias": None}],
            "data_keys": {
                "timeseries": ["humidity", "soil_moisture"],
                "functions": ["dew_point"],
            },
        },
    ]

    assert collect_global_values(dashboards) == {
        "aliases": ["Soil", "Weather"],
        "timeseries": ["humidity", "soil_moisture", "temperature"],
        "attributes": ["latitude"],
        "functions": ["dew_point"],
    }


def test_inventory_owner_is_direct_without_summary_forwarding() -> None:
    """Keep fleet aggregation off the one-dashboard summary surface."""
    command_source = VARIABLE_COMMAND.read_text(encoding="utf-8")
    moved_names = {
        "collect_global_alias_names",
        "collect_global_data_keys",
        "collect_global_values",
    }

    assert thingsboard_variable_inventory.__all__ == ["collect_global_values"]
    assert not moved_names.intersection(thingsboard_variable_summary.__dict__)
    assert "thingsboard_variable_inventory import collect_global_values" in command_source
    assert "thingsboard_variable_summary import summarize_dashboard" in command_source
