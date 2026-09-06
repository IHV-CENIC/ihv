"""Shared InfluxDB probe fixtures for the split dashboard probe suites."""

from __future__ import annotations

from io import BytesIO

from dashboard.influxdb import influxdb_auth

__all__ = ["JsonResponse", "request_context"]


def request_context() -> influxdb_auth.InfluxRequestContext:
    """Build a stable authenticated InfluxDB context for focused probe tests."""
    return influxdb_auth.InfluxRequestContext(
        base_url="https://influx.example.invalid",
        config={"org": "IHV"},
        headers={"Authorization": "Token fake"},
        auth_mode="token",
        ssl_context=None,
    )


class JsonResponse(BytesIO):
    """Provide the context-manager response shape used by urllib."""

    def __enter__(self) -> JsonResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None
