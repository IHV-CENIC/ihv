"""Read the settings that sensor service clients share.

The InfluxDB and ThingsBoard clients and the PurpleAir provisioning runtime load one YAML
config section, decide TLS verification, detect placeholder values, and normalize the
service base URL with these helpers. Each client keeps its own section name and checks.
"""

from __future__ import annotations

import ssl
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import yaml

__all__ = [
    "build_ssl_context",
    "is_placeholder",
    "load_config_section",
    "normalize_influxdb_base_url",
    "normalize_thingsboard_base_url",
]


def load_config_section(path: Path, section: str) -> dict[str, Any]:
    """Load and return one required top-level configuration section from YAML."""
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    config = payload.get(section)
    if not isinstance(config, dict):
        raise ValueError(f"Missing top-level '{section}' config")
    return config


def build_ssl_context(config: dict[str, Any]) -> ssl.SSLContext | None:
    """Return an SSL context override when TLS verification is disabled."""
    verify_tls = config.get("verify_tls", True)
    if verify_tls:
        return None
    return ssl._create_unverified_context()


def is_placeholder(value: str | None) -> bool:
    """Return whether a config string is missing or still uses a placeholder value."""
    if value is None:
        return True
    stripped = value.strip()
    return not stripped or stripped.startswith("replace-with")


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
