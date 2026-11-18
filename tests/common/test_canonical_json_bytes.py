"""Protect the exact finite JSON bytes used by persisted content identities."""

import pytest

from common.io.json_helpers import canonical_json_bytes


@pytest.mark.parametrize(
    "value,expected",
    [
        (None, b"null"),
        ({"z": 1, "a": [True, None]}, b'{"a":[true,null],"z":1}'),
        ({"b": 1, "a": "é"}, rb'{"a":"\u00e9","b":1}'),
        ({"zero": -0.0}, b'{"zero":-0.0}'),
    ],
)
def test_persisted_identity_bytes_keep_order_escaping_and_number_format(value, expected):
    """Keep independently specified bytes stable across all identity consumers."""
    assert canonical_json_bytes(value) == expected


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nested_nonfinite_values_cannot_identify_an_artifact(value):
    """Reject non-finite numbers even when nested inside otherwise valid JSON."""
    with pytest.raises(ValueError):
        canonical_json_bytes({"values": [value]})


def test_unsupported_values_keep_the_standard_encoding_failure():
    """Do not turn an unsupported object into text when binding artifact identity."""
    with pytest.raises(TypeError):
        canonical_json_bytes({"value": object()})
