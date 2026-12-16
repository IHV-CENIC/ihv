"""Regression tests for the InfluxDB variable inventory, Markdown, and command owners."""

from __future__ import annotations

from pathlib import Path

import pytest

from sensors.influxdb.management import (
    influxdb_auth,
    influxdb_variable_markdown,
    influxdb_variables,
)
from tests.support.influxdb_management_support import request_context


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
        values = (
            ["_measurement", "_start", "device_name"]
            if "measurementTagKeys" in query
            else ["sensor-1"]
        )
        return ",result,table,_value\n" + "".join(f",,0,{value}\n" for value in values)

    monkeypatch.setattr(influxdb_variables, "load_request_context", lambda _: context)
    monkeypatch.setattr(
        influxdb_variables,
        "_measurement_names",
        lambda received_context, *, bucket_name, range_start: (
            calls.append((received_context, bucket_name, range_start)) or ["device_uplink"]
        ),
    )
    monkeypatch.setattr(
        influxdb_variables,
        "_api_flux_query",
        fake_api_flux_query,
    )

    inventory = influxdb_variables.collect_inventory(Path("influx.yaml"), "ihv", "-30d")

    assert inventory["base_url"] == context.base_url
    assert inventory["auth_mode"] == "token"
    assert inventory["measurements"] == [
        {"name": "device_uplink", "tags": [{"name": "device_name", "values": ["sensor-1"]}]},
    ]
    assert len(calls) == 3
    assert inventory["global_tags"] == [
        {"name": "device_name", "measurements": ["device_uplink"], "values": ["sensor-1"]}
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


def test_render_influxdb_variables_markdown_handles_empty_values() -> None:
    """Render tag inventories cleanly when a measurement tag has no values."""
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


def test_influxdb_variables_owns_complete_collection_and_retains_markdown_adapter() -> None:
    """Keep the complete inventory public and share the real Markdown renderer."""
    assert influxdb_variables.__all__ == ["collect_inventory", "main"]
    assert influxdb_variable_markdown.__all__ == ["render_variables_markdown"]
    assert not hasattr(influxdb_variables, "is_system_tag")
    assert not hasattr(influxdb_variables, "measurement_tag_keys")
    assert not hasattr(influxdb_variables, "measurement_tag_values")
