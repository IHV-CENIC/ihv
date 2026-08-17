"""Test the shared InfluxDB line-protocol component renderer."""

import pytest

from dashboard.influxdb.line_protocol import (
    escape_measurement,
    escape_tag,
    render_field_value,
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


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, "true"),
        (False, "false"),
        (12, "12i"),
        (4.25, "4.25"),
        ('out"side', '"out\\"side"'),
        ("line\nnext", '"line\\nnext"'),
    ],
)
def test_render_field_value_preserves_supported_scalar_types(
    value: object,
    expected: str,
) -> None:
    """Render supported field scalars with type and string boundaries intact."""

    assert render_field_value(value) == expected


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
def test_render_field_value_rejects_nonfinite_floats(value: float) -> None:
    """Reject field values that InfluxDB cannot store safely."""

    with pytest.raises(ValueError, match="fields must be finite"):
        render_field_value(value)


def test_render_field_value_rejects_unsupported_objects() -> None:
    """Reject composite values instead of relying on ambiguous string conversion."""

    with pytest.raises(ValueError, match="Unsupported InfluxDB field type: list"):
        render_field_value([])
