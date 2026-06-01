"""Shared helpers for loading top-level config sections and TLS settings."""

from __future__ import annotations

import ssl
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]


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
