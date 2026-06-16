"""Shared service-specific helpers for normalizing API base URLs."""

from __future__ import annotations

from urllib.parse import urlsplit, urlunsplit

__all__ = ["normalize_influxdb_base_url", "normalize_thingsboard_base_url"]


def _normalize_service_base_url(raw_url: str, *, service_name: str) -> str:
    """Normalize one service base URL down to scheme and host components."""
    parts = urlsplit(raw_url)
    if not parts.scheme or not parts.netloc:
        raise ValueError(f"Invalid {service_name} URL: {raw_url}")
    return urlunsplit((parts.scheme, parts.netloc, "", "", "")).rstrip("/")


def normalize_influxdb_base_url(raw_url: str) -> str:
    """Normalize an InfluxDB base URL down to scheme and host components."""
    return _normalize_service_base_url(raw_url, service_name="InfluxDB")


def normalize_thingsboard_base_url(raw_url: str) -> str:
    """Normalize a ThingsBoard base URL down to scheme and host components."""
    return _normalize_service_base_url(raw_url, service_name="ThingsBoard")
