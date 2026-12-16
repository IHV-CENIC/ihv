"""Regression tests for the InfluxDB bucket inventory, summary, and command owners."""

from __future__ import annotations

from pathlib import Path

import pytest

from sensors.influxdb.management import (
    influxdb_bucket_inventory,
    influxdb_inventory,
    influxdb_inventory_summary,
)
from tests.support.influxdb_management_support import request_context


def test_bucket_inventory_reuses_one_loaded_request_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass the canonical context through bucket, measurement, and field discovery."""
    context = request_context()
    calls: list[object] = []

    monkeypatch.setattr(influxdb_bucket_inventory, "load_request_context", lambda _: context)
    monkeypatch.setattr(
        influxdb_bucket_inventory,
        "_api_get_json",
        lambda received_context, path: (
            calls.append((received_context, path))
            or {"buckets": [{"id": "bucket-1", "name": "ihv"}]}
        ),
    )
    monkeypatch.setattr(
        influxdb_bucket_inventory,
        "_measurement_names",
        lambda received_context, *, bucket_name, range_start: (
            calls.append((received_context, bucket_name, range_start)) or ["device_uplink"]
        ),
    )
    monkeypatch.setattr(
        influxdb_bucket_inventory,
        "field_names",
        lambda **kwargs: calls.append(kwargs) or ["rssi"],
    )

    inventory = influxdb_bucket_inventory.collect_inventory(Path("influx.yaml"), "-30d")

    assert inventory["base_url"] == context.base_url
    assert inventory["auth_mode"] == "token"
    assert inventory["buckets"][0]["measurements"] == [
        {"name": "device_uplink", "fields": ["rssi"]},
    ]
    assert calls[0] == (context, "/api/v2/buckets?org=IHV")
    assert all(call[0] is context for call in calls[:2])
    assert calls[2]["request_context"] is context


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

    influxdb_inventory_summary.print_summary(inventory)
    captured = capsys.readouterr()

    assert "InfluxDB base URL: https://influx.example.invalid" in captured.out
    assert "Auth mode: token" in captured.out
    assert "- Bucket: ihv" in captured.out
    assert "Retention seconds: 3600" in captured.out
    assert "Measurement: device_uplink" in captured.out
    assert "Fields: rssi, snr" in captured.out


def test_influxdb_bucket_owners_are_direct_without_command_forwarding() -> None:
    """Keep collection and summary APIs off the stable package command surface."""
    command_source = Path(influxdb_inventory.__file__).read_text(encoding="utf-8")

    assert influxdb_bucket_inventory.__all__ == [
        "collect_inventory",
        "field_names",
        "summarize_bucket",
    ]
    assert influxdb_inventory_summary.__all__ == ["print_summary"]
    assert influxdb_inventory.__all__ == ["main"]
    assert not set(influxdb_bucket_inventory.__all__).intersection(influxdb_inventory.__dict__)
    assert not set(influxdb_inventory_summary.__all__).intersection(
        influxdb_inventory.__dict__
    )
    assert "collect_inventory as _collect_inventory" in command_source
    assert "print_summary as _print_summary" in command_source


def test_influxdb_inventory_command_keeps_domain_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass InfluxDB configuration and range through the shared command lifecycle."""

    calls: list[tuple[Path, str]] = []
    summaries: list[dict[str, object]] = []
    monkeypatch.setattr(
        influxdb_inventory,
        "_collect_inventory",
        lambda config, range_start: (
            calls.append((config, range_start)) or {"service": "influxdb"}
        ),
    )
    monkeypatch.setattr(influxdb_inventory, "_print_summary", summaries.append)

    assert influxdb_inventory.main(("--config", "influx.yaml", "--range-start", "-30d")) == 0
    assert calls == [(Path("influx.yaml"), "-30d")]
    assert summaries == [{"service": "influxdb"}]
