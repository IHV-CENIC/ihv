"""Packet identity and value validation at the payload-repair read boundary."""

from __future__ import annotations

from typing import Any

import pytest

from sensors.reconciliation import thingsboard_payload_repair_reads as reads
from sensors.reconciliation.sensor_store_frame_identity import FrameIdentity


class _Cursor:
    """Supply selected rows and retain query and cursor-lifetime evidence.

    The fake is also its own connection. It counts each cursor it opens and closes, so
    ``closed`` holds only when every opened cursor has closed.
    """

    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.rows = rows
        self.executions: list[tuple[str, object]] = []
        self.opened = 0
        self.open = 0

    @property
    def closed(self) -> bool:
        return self.opened > 0 and self.open == 0

    def __enter__(self) -> _Cursor:
        self.opened += 1
        self.open += 1
        return self

    def __exit__(self, *_args: object) -> None:
        self.open -= 1

    def execute(self, sql: str, parameters: object) -> None:
        self.executions.append((sql, parameters))

    def fetchall(self) -> list[tuple[int, str]]:
        _sql, (keys,) = self.executions[-1]
        return [(7, keys[0])]

    def __iter__(self):
        return iter(self.rows)

    def cursor(self) -> _Cursor:
        return self


def test_thingsboard_read_preserves_scalar_types_and_exact_packet_identity() -> None:
    """Return typed source values only after closing the bounded read cursor."""

    cursor = _Cursor([(1000, 42, None, None, None, True), (1001, 43, 2.5, None, None, None)])
    assert reads.read_thingsboard_scalar_values(
        cursor,
        device_id="device",
        frame_counter_key=8,
        key="data_temp",
        start_ms=900,
        end_ms=1100,
    ) == {FrameIdentity(1000, 42): True, FrameIdentity(1001, 43): 2.5}
    assert cursor.opened == 2
    assert cursor.closed
    assert [args for _sql, args in cursor.executions] == [
        (["data_temp"],),
        (8, "device", 7, 900, 1100),
    ]


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([(1000, 42, None, None, None, None)], "malformed ThingsBoard value"),
        ([(1000, 42, float("inf"), None, None, None)], "non-finite ThingsBoard value"),
        ([(1000, 42, 1.0, None, None, None)] * 2, "duplicate ThingsBoard packet value"),
    ],
)
def test_thingsboard_read_rejects_unrepairable_rows(rows, message) -> None:
    """Reject invalid evidence after the source cursor has closed."""

    cursor = _Cursor(rows)
    with pytest.raises(ValueError, match=message):
        reads.read_thingsboard_scalar_values(
            cursor,
            device_id="device",
            frame_counter_key=8,
            key="data_temp",
            start_ms=900,
            end_ms=1100,
        )
    assert cursor.closed


def test_postgres_read_retains_nanoseconds_and_field_presence() -> None:
    """Keep exact write identity separate from millisecond frame matching."""

    cursor = _Cursor([("packet", 1_000_123_456, 42, False, None)])
    rows = reads.read_postgres_payload_rows(
        cursor,
        dev_eui="eui",
        object_key="temp",
        start_ms=900,
        end_ms=1100,
    )
    assert len(rows) == 1
    row = rows[0]
    assert row.identity == FrameIdentity(1000, 42)
    assert row.observed_at_ns == 1_000_123_456
    assert row.deduplication_id == "packet"
    assert row.has_value is False
    assert row.value is None
    assert cursor.closed
    assert cursor.executions[0][1] == ("temp", "temp", "eui", 900_000_000, 1_100_000_000)
