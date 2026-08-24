"""Test canonical Influx device-window replay rendering."""

import pytest

from dashboard.influxdb import replay_primary_device_window
from dashboard.influxdb.replay_primary_device_window import (
    _field_literal,
    line_protocol,
)
from scripts.time_helpers import parse_rfc3339_ns


def test_timestamp_parser_has_one_shared_owner() -> None:
    assert parse_rfc3339_ns("2026-08-11T18:43:40.221548915Z")[1] == (1_786_473_820_221_548_915)
    assert not hasattr(replay_primary_device_window, "_timestamp_ns")


def test_line_protocol_preserves_dynamic_device_tags_and_float_type() -> None:
    row = {
        "measurement": "device_uplink",
        "field": "snr",
        "timestamp": "2026-08-11T18:43:40.221548915Z",
        "value_text": "-1.2",
        "value_type": "float",
        "application_name": "soil app",
        "dev_eui": "a84041",
        "device_name": "SE0X-LS-1",
        "dr": "3",
        "f_port": "",
        "frequency": "903500000",
    }

    line = line_protocol(row)

    assert line.startswith("device_uplink,application_name=soil\\ app,dev_eui=a84041")
    assert ",dr=3,frequency=903500000 snr=-1.2 " in line
    assert line.endswith(" 1786473820221548915")


def test_field_literals_preserve_non_float_types() -> None:
    assert _field_literal("string", 'a"b') == '"a\\"b"'
    assert _field_literal("boolean", "true") == "true"
    assert _field_literal("integer", "42") == "42i"
    assert _field_literal("unsigned", "42") == "42u"
    with pytest.raises(ValueError, match="invalid boolean"):
        _field_literal("boolean", "1")
