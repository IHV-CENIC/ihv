"""Check the settings helpers that sensor service clients share."""

from __future__ import annotations

from pathlib import Path

import pytest

from sensors.transport import service_config
from sensors.transport.service_config import (
    build_ssl_context,
    is_placeholder,
    load_config_section,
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


def test_module_exports_service_helpers_but_not_the_generic_normalizer() -> None:
    """Expose service-specific URL helpers instead of the generic implementation detail."""
    assert service_config.__all__ == [
        "build_ssl_context",
        "is_placeholder",
        "load_config_section",
        "normalize_influxdb_base_url",
        "normalize_thingsboard_base_url",
    ]
    assert not hasattr(service_config, "normalize_base_url")


@pytest.mark.parametrize(
    "value", [None, "", "   ", "replace-with-token", " replace-with-url "]
)
def test_missing_and_template_values_are_placeholders(value: str | None) -> None:
    """An unset, blank, or ``replace-with`` value still needs a real setting."""
    assert is_placeholder(value)


def test_a_real_value_is_not_a_placeholder() -> None:
    """A value that only contains the marker later in the text is a real setting."""
    assert not is_placeholder("token-replace-with")


def test_config_section_loads_one_mapping_and_tls_follows_it(tmp_path: Path) -> None:
    """A section loads as a mapping, and only ``verify_tls: false`` returns a context."""
    path = tmp_path / "config.yaml"
    path.write_text("influxdb:\n  url: https://x.invalid\n  verify_tls: false\n", "utf-8")

    section = load_config_section(path, "influxdb")

    assert section["url"] == "https://x.invalid"
    assert build_ssl_context(section) is not None
    assert build_ssl_context({"url": "https://x.invalid"}) is None
    with pytest.raises(ValueError, match="Missing top-level 'thingsboard' config"):
        load_config_section(path, "thingsboard")
