"""Shared InfluxDB probe fixtures for the split dashboard probe suites."""

from __future__ import annotations

from sensors.influxdb.management import influxdb_auth

__all__ = ["request_context"]


def request_context() -> influxdb_auth.InfluxRequestContext:
    """Build a stable authenticated InfluxDB context for focused probe tests."""
    return influxdb_auth.InfluxRequestContext(
        base_url="https://influx.example.invalid",
        config={"org": "IHV"},
        headers={"Authorization": "Token fake"},
        auth_mode="token",
        ssl_context=None,
    )
