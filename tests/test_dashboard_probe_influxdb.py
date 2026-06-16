"""Regression tests for InfluxDB dashboard probe helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from dashboard.influxdb import (
    influxdb_common,
    influxdb_inventory,
    influxdb_variables,
)
from scripts import config_loading


def test_influxdb_auth_helpers_share_one_contract(tmp_path: Path) -> None:
    """Keep the Influx inventory and variable probes on one shared auth/config contract."""
    config_path = tmp_path / "influx.yaml"
    config_path.write_text(
        "influxdb:\n"
        "  url: https://influx.example.invalid/api/v2\n"
        "  verify_tls: false\n"
        "  auth:\n"
        "    username: reader\n"
        "    password: secret\n"
        "    token_read: replace-with-token\n",
        encoding="utf-8",
    )

    inventory_config = influxdb_common.load_config(config_path)
    variables_config = influxdb_common.load_config(config_path)
    expected_auth_header = "Basic cmVhZGVyOnNlY3JldA=="

    assert inventory_config == variables_config
    assert influxdb_common.basic_auth_header(inventory_config) == expected_auth_header
    assert influxdb_common.basic_auth_header(variables_config) == expected_auth_header
    assert influxdb_common.build_auth_headers(inventory_config) == (
        {"Authorization": expected_auth_header},
        "basic-bootstrap",
    )
    assert influxdb_common.build_auth_headers(variables_config) == (
        {"Authorization": expected_auth_header},
        "basic-bootstrap",
    )
    assert config_loading.build_ssl_context(inventory_config) is not None


def test_influxdb_flux_query_helpers_share_org_validation() -> None:
    """Keep both Influx probes on one shared pre-request org validation path."""
    query_kwargs = {
        "base_url": "https://influx.example.invalid",
        "config": {"auth": {}},
        "headers": {"Authorization": "Token fake"},
        "query": 'from(bucket: "ihv") |> range(start: -1d)',
        "ssl_context": None,
    }

    assert influxdb_inventory.api_flux_query is influxdb_common.api_flux_query
    assert influxdb_variables.api_flux_query is influxdb_common.api_flux_query
    with pytest.raises(ValueError, match="InfluxDB config requires org_id or org"):
        influxdb_inventory.api_flux_query(**query_kwargs)

    with pytest.raises(ValueError, match="InfluxDB config requires org_id or org"):
        influxdb_variables.api_flux_query(**query_kwargs)


def test_influxdb_measurement_helpers_share_one_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the inventory and variables probes on one shared measurement query helper."""
    calls: list[dict[str, object]] = []

    def fake_api_flux_query(**kwargs: object) -> str:
        """Stub InfluxDB flux query that records calls and returns sample measurements."""
        calls.append(dict(kwargs))
        return ",result,table,_value\n,,0,device_uplink\n,,0,device_status\n"

    monkeypatch.setattr(influxdb_common, "api_flux_query", fake_api_flux_query)
    assert influxdb_inventory.measurement_names is influxdb_common.measurement_names
    assert influxdb_variables.measurements is influxdb_common.measurement_names

    inventory_measurements = influxdb_inventory.measurement_names(
        base_url="https://influx.example.invalid",
        bucket_name="ihv",
        config={"org": "IHV"},
        headers={"Authorization": "Token fake"},
        ssl_context=None,
        range_start="-30d",
    )
    variable_measurements = influxdb_variables.measurements(
        base_url="https://influx.example.invalid",
        bucket_name="ihv",
        config={"org": "IHV"},
        headers={"Authorization": "Token fake"},
        ssl_context=None,
        range_start="-30d",
    )

    assert inventory_measurements == ["device_status", "device_uplink"]
    assert variable_measurements == ["device_status", "device_uplink"]
    assert len(calls) == 2
    assert all(
        call["query"]
        == 'import "influxdata/influxdb/schema"\n\n'
        'schema.measurements(bucket: "ihv", start: -30d)'
        for call in calls
    )


def test_render_influxdb_variables_markdown_handles_empty_values_and_system_tags() -> None:
    """Render tag inventories cleanly and keep system-tag filtering behavior explicit."""
    assert influxdb_variables.is_system_tag("_measurement") is True
    assert influxdb_variables.is_system_tag("device_name") is False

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

    rendered = influxdb_variables.render_variables_markdown(inventory)

    assert "# InfluxDB Variables" in rendered
    assert "- `device_name` (1 measurements): `sensor-1`, `sensor-2`" in rendered
    assert "- `empty_tag`: No values returned" in rendered


def test_print_influxdb_summary_lists_bucket_measurements_and_fields(capsys) -> None:
    """Print a concise inventory summary for buckets, retention, and fields."""
    inventory = {
        "base_url": "https://influx.example.invalid",
        "auth_mode": "token",
        "buckets": [
            {
                "name": "ihv",
                "retention_seconds": 3600,
                "measurements": [
                    {
                        "name": "device_uplink",
                        "fields": ["rssi", "snr"],
                    }
                ],
            }
        ],
    }

    influxdb_inventory.print_summary(inventory)
    captured = capsys.readouterr()

    assert "InfluxDB base URL: https://influx.example.invalid" in captured.out
    assert "Auth mode: token" in captured.out
    assert "- Bucket: ihv" in captured.out
    assert "Retention seconds: 3600" in captured.out
    assert "Measurement: device_uplink" in captured.out
    assert "Fields: rssi, snr" in captured.out
