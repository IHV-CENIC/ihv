"""Regression tests for the InfluxDB variable inventory, Markdown, and command owners."""

from __future__ import annotations

from pathlib import Path

import pytest

from dashboard.influxdb import (
    influxdb_auth,
    influxdb_variable_inventory,
    influxdb_variable_markdown,
    influxdb_variables,
)
from tests.dashboard_probe_influxdb_support import request_context


def test_variable_probe_reuses_one_loaded_request_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass one context through measurement and shared tag-schema discovery."""
    context = request_context()
    calls: list[object] = []

    def fake_api_flux_query(
        received_context: influxdb_auth.InfluxRequestContext,
        query: str,
    ) -> str:
        calls.append((received_context, query))
        value = "device_name" if "measurementTagKeys" in query else "sensor-1"
        return f",result,table,_value\n,,0,{value}\n"

    monkeypatch.setattr(influxdb_variable_inventory, "load_request_context", lambda _: context)
    monkeypatch.setattr(
        influxdb_variable_inventory,
        "_measurement_names",
        lambda received_context, *, bucket_name, range_start: (
            calls.append((received_context, bucket_name, range_start)) or ["device_uplink"]
        ),
    )
    monkeypatch.setattr(
        influxdb_variable_inventory,
        "_api_flux_query",
        fake_api_flux_query,
    )

    inventory = influxdb_variable_inventory.collect_inventory(
        Path("influx.yaml"), "ihv", "-30d"
    )

    assert inventory["base_url"] == context.base_url
    assert inventory["auth_mode"] == "token"
    assert inventory["measurements"] == [
        {"name": "device_uplink", "tags": [{"name": "device_name", "values": ["sensor-1"]}]},
    ]
    assert all(call[0] is context for call in calls)
    assert calls[1][1] == (
        'import "influxdata/influxdb/schema"\n\n'
        "schema.measurementTagKeys(\n"
        '  bucket: "ihv",\n'
        '  measurement: "device_uplink",\n'
        "  start: -30d,\n"
        ")"
    )
    assert calls[2][1] == (
        'import "influxdata/influxdb/schema"\n\n'
        "schema.measurementTagValues(\n"
        '  bucket: "ihv",\n'
        '  measurement: "device_uplink",\n'
        '  tag: "device_name",\n'
        "  start: -30d,\n"
        ")"
    )


def test_render_influxdb_variables_markdown_handles_empty_values_and_system_tags() -> None:
    """Render tag inventories cleanly and keep system-tag filtering behavior explicit."""
    assert influxdb_variable_inventory.is_system_tag("_measurement") is True
    assert influxdb_variable_inventory.is_system_tag("device_name") is False

    inventory = {
        "base_url": "https://influx.example.invalid",
        "bucket": "ihv",
        "range_start": "-30d",
        "auth_mode": "session",
        "global_tags": [
            {
                "name": "device_name",
                "measurements": ["device_uplink"],
                "values": ["sensor-1", "sensor-2"],
            }
        ],
        "measurements": [
            {
                "name": "device_uplink",
                "tags": [
                    {"name": "device_name", "values": ["sensor-1", "sensor-2"]},
                    {"name": "empty_tag", "values": []},
                ],
            }
        ],
    }

    rendered = influxdb_variable_markdown.render_variables_markdown(inventory)

    assert "# InfluxDB Variables" in rendered
    assert "- `device_name` (1 measurements): `sensor-1`, `sensor-2`" in rendered
    assert "- `empty_tag`: No values returned" in rendered


def test_influxdb_variable_owners_are_direct_without_command_forwarding() -> None:
    """Keep collection and Markdown APIs off the stable package command surface."""
    command_source = Path(influxdb_variables.__file__).read_text(encoding="utf-8")

    assert influxdb_variable_inventory.__all__ == [
        "collect_inventory",
        "is_system_tag",
    ]
    assert not hasattr(influxdb_variable_inventory, "measurement_tag_keys")
    assert not hasattr(influxdb_variable_inventory, "measurement_tag_values")
    assert influxdb_variable_markdown.__all__ == ["render_variables_markdown"]
    assert influxdb_variables.__all__ == ["main"]
    assert not set(influxdb_variable_inventory.__all__).intersection(
        influxdb_variables.__dict__
    )
    assert not set(influxdb_variable_markdown.__all__).intersection(
        influxdb_variables.__dict__
    )
    assert "collect_inventory as _collect_inventory" in command_source
    assert "render_variables_markdown as _render_variables_markdown" in command_source
