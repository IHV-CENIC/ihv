"""Regression tests for shared dashboard service helper contracts."""

from __future__ import annotations

import pytest

import common.config.service_urls as service_urls
from common.config.service_urls import (
    normalize_influxdb_base_url,
    normalize_thingsboard_base_url,
)


def test_service_base_url_normalizers_share_one_contract() -> None:
    """Normalize ThingsBoard and InfluxDB URLs through the shared service helpers."""
    raw_url = "https://example.invalid:9443/api/v1/devices?foo=bar"

    assert normalize_thingsboard_base_url(raw_url) == "https://example.invalid:9443"
    assert normalize_influxdb_base_url(raw_url) == "https://example.invalid:9443"

    with pytest.raises(ValueError, match="Invalid ThingsBoard URL"):
        normalize_thingsboard_base_url("example.invalid/no-scheme")

    with pytest.raises(ValueError, match="Invalid InfluxDB URL"):
        normalize_influxdb_base_url("example.invalid/no-scheme")


def test_service_url_module_exports_only_service_specific_normalizers() -> None:
    """Expose service-specific URL helpers instead of the generic implementation detail."""
    assert service_urls.__all__ == [
        "normalize_influxdb_base_url",
        "normalize_thingsboard_base_url",
    ]
    assert not hasattr(service_urls, "normalize_base_url")
