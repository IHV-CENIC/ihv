"""Test canonical Influx device-window replay rendering, windowing, and batching."""

from argparse import Namespace
from collections import Counter
from datetime import datetime, timezone

import pytest

from sensors.influxdb import replay_primary_device_window
from sensors.influxdb.replay_primary_device_window import (
    _counts_by_prefix,
    _day_windows,
    _field_literal,
    _LineBatch,
    _replay_settings,
    _ReplaySettings,
    line_protocol,
)
from common.values.time_helpers import parse_rfc3339_ns


def _utc(day: int, hour: int = 0) -> datetime:
    """Build one aware UTC timestamp inside the fixed test month."""

    return datetime(2026, 8, day, hour, tzinfo=timezone.utc)


def _settings(*, apply: bool, batch_lines: int = 2) -> _ReplaySettings:
    """Build replay settings for the batching tests."""

    return _ReplaySettings(
        influx_url="https://influx.example",
        token="secret-token",
        org="IHV",
        bucket="ihv",
        start=_utc(11),
        end=_utc(12),
        batch_lines=batch_lines,
        apply=apply,
    )


def test_timestamp_parser_has_one_shared_owner() -> None:
    """Parse replay timestamps through the shared owner, not a module-local copy."""

    assert parse_rfc3339_ns("2026-08-11T18:43:40.221548915Z")[1] == (1_786_473_820_221_548_915)
    assert not hasattr(replay_primary_device_window, "_timestamp_ns")


def test_line_protocol_preserves_dynamic_device_tags_and_float_type() -> None:
    """Carry every present device tag into line protocol and keep the float type."""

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
    """Render string, boolean, integer, and unsigned fields with their own suffixes."""

    assert _field_literal("string", 'a"b') == '"a\\"b"'
    assert _field_literal("boolean", "true") == "true"
    assert _field_literal("integer", "42") == "42i"
    assert _field_literal("unsigned", "42") == "42u"
    with pytest.raises(ValueError, match="invalid boolean"):
        _field_literal("boolean", "1")


def test_day_windows_cover_the_range_without_overlap_or_a_long_tail() -> None:
    """Split the window into whole days and end the last one exactly at the range end."""

    assert list(_day_windows(_utc(11), _utc(13, 6))) == [
        (_utc(11), _utc(12)),
        (_utc(12), _utc(13)),
        (_utc(13), _utc(13, 6)),
    ]
    assert list(_day_windows(_utc(11), _utc(11, 6))) == [(_utc(11), _utc(11, 6))]
    assert list(_day_windows(_utc(11), _utc(11))) == []


def test_replay_settings_reject_an_unusable_batch_size_or_window(monkeypatch) -> None:
    """Resolve the token first, then reject a non-positive batch size or empty window."""

    def args(**overrides: object) -> Namespace:
        values = {
            "influx_url": "https://influx.example",
            "influx_token_env": "REPLAY_TOKEN",
            "org": "IHV",
            "bucket": "ihv",
            "start": "2026-08-11T00:00:00Z",
            "end": "2026-08-12T00:00:00Z",
            "batch_lines": 500,
            "apply": False,
        }
        return Namespace(**{**values, **overrides})

    monkeypatch.delenv("REPLAY_TOKEN", raising=False)
    with pytest.raises(ValueError):
        _replay_settings(args(batch_lines=0))

    monkeypatch.setenv("REPLAY_TOKEN", "secret-token")
    settings = _replay_settings(args())
    assert settings.token == "secret-token"
    assert (settings.start, settings.end) == (_utc(11), _utc(12))

    with pytest.raises(ValueError, match="batch-lines must be positive"):
        _replay_settings(args(batch_lines=0))
    with pytest.raises(ValueError, match="end must be after start"):
        _replay_settings(args(end="2026-08-11T00:00:00Z"))


def test_line_batch_writes_full_batches_and_the_remainder(monkeypatch) -> None:
    """Write once per full batch and once more for the lines left at the end."""

    written: list[list[str]] = []
    monkeypatch.setattr(
        replay_primary_device_window,
        "_write_batch",
        lambda _settings, lines: written.append(list(lines)) or 204,
    )

    batch = _LineBatch(_settings(apply=True, batch_lines=2))
    for line in ("a", "b", "c"):
        batch.add(line)
    assert written == [["a", "b"]]

    batch.flush()
    assert written == [["a", "b"], ["c"]]
    assert batch.lines == []
    assert batch.statuses == Counter({204: 2})

    batch.flush()
    assert written == [["a", "b"], ["c"]]


def test_line_batch_buffers_nothing_during_a_dry_run(monkeypatch) -> None:
    """Keep a dry run from holding every rendered line it will never write."""

    monkeypatch.setattr(
        replay_primary_device_window,
        "_write_batch",
        lambda _settings, _lines: pytest.fail("a dry run must not write"),
    )

    batch = _LineBatch(_settings(apply=False))
    for index in range(50):
        batch.add(f"line-{index}")
    batch.flush()

    assert batch.lines == []
    assert batch.statuses == Counter()


def test_counts_by_prefix_projects_one_report_section_in_key_order() -> None:
    """Strip the counter prefix and leave the other sections untouched."""

    counts = Counter(
        {
            "point_count": 3,
            "measurement:device_uplink": 2,
            "measurement:battery": 1,
            "type:float": 3,
        }
    )

    assert _counts_by_prefix(counts, "measurement:") == {"battery": 1, "device_uplink": 2}
    assert _counts_by_prefix(counts, "type:") == {"float": 3}
    assert _counts_by_prefix(counts, "missing:") == {}
