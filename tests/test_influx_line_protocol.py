"""Test the shared InfluxDB line-protocol component renderer."""

from dashboard.influxdb.line_protocol import (
    escape_measurement,
    escape_tag,
    render_tags,
)


def test_escape_measurement_uses_measurement_contract() -> None:
    """Escape measurement delimiters without applying tag-only equals escaping."""

    assert escape_measurement(r"soil\ temp,raw=value") == r"soil\\\ temp\,raw=value"


def test_render_tags_preserves_order_and_escapes_keys_and_values() -> None:
    """Render deterministic tags with the shared tag-key and tag-value contract."""

    tags = {"device name": "soil=1", "path": r"A,B\C"}

    assert escape_tag("device name") == r"device\ name"
    assert render_tags(tags) == r"device\ name=soil\=1,path=A\,B\\C"
