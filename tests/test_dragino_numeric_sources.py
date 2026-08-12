"""Tests for direct ThingsBoard cursor ownership in Dragino materialization."""

from __future__ import annotations

from typing import Any

from dashboard.influxdb.dragino_numeric_planning import NUMERIC_KEYS
from dashboard.influxdb.dragino_numeric_sources import (
    numeric_source_key_ids,
    stream_numeric_rows,
)


class _KeyCursor:
    """Capture the numeric telemetry-key lookup."""

    def __init__(self) -> None:
        self.parameters: tuple[object, ...] | None = None

    def __enter__(self) -> _KeyCursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, _query: str, parameters: tuple[object, ...]) -> None:
        self.parameters = parameters

    def fetchall(self) -> list[tuple[int, str]]:
        return [(1, "f_cnt"), (2, "data_temp_SOIL")]


class _KeyConnection:
    """Return one context-managed key cursor."""

    def __init__(self) -> None:
        self.current_cursor = _KeyCursor()

    def cursor(self) -> _KeyCursor:
        return self.current_cursor


def test_numeric_source_key_ids_selects_schema_and_packet_correlation_keys() -> None:
    """Keep the database key projection bounded to direct planning inputs."""

    connection = _KeyConnection()

    result = numeric_source_key_ids(connection)

    assert result == {1: "f_cnt", 2: "data_temp_SOIL"}
    assert connection.current_cursor.parameters is not None
    requested = connection.current_cursor.parameters[0]
    assert isinstance(requested, list)
    assert set(requested) == NUMERIC_KEYS | {"f_cnt", "f_port"}


class _StreamCursor:
    """Expose one iterable server-side telemetry-key cursor."""

    def __init__(self, rows_by_key: dict[str, list[tuple[Any, ...]]]) -> None:
        self.rows_by_key = rows_by_key
        self.rows: list[tuple[Any, ...]] = []
        self.parameters: tuple[object, ...] | None = None
        self.itersize = 0
        self.closed = False

    def execute(self, _query: str, parameters: tuple[object, ...]) -> None:
        self.parameters = parameters
        self.rows = self.rows_by_key[str(parameters[0])]

    def __iter__(self):
        return iter(self.rows)

    def close(self) -> None:
        self.closed = True


class _StreamConnection:
    """Create named cursors while retaining them for assertions."""

    def __init__(self, rows_by_key: dict[str, list[tuple[Any, ...]]]) -> None:
        self.rows_by_key = rows_by_key
        self.cursors: list[tuple[str, _StreamCursor]] = []

    def cursor(self, *, name: str) -> _StreamCursor:
        cursor = _StreamCursor(self.rows_by_key)
        self.cursors.append((name, cursor))
        return cursor


def test_stream_numeric_rows_merges_named_cursors_and_closes_them() -> None:
    """Stream rows in timestamp/key order and release every server-side cursor."""

    rows_by_key = {
        "data_temp_SOIL": [
            ("data_temp_SOIL", 100, 1.0, None, None, None),
            ("data_temp_SOIL", 300, 3.0, None, None, None),
        ],
        "f_port": [
            ("f_port", 200, None, 2, None, None),
            ("f_port", 300, None, 2, None, None),
        ],
    }
    connection = _StreamConnection(rows_by_key)

    rows = list(
        stream_numeric_rows(
            connection,
            device_id="device-id",
            key_ids={2: "f_port", 1: "data_temp_SOIL"},
            start_ms=50,
            end_ms=350,
        )
    )

    assert [(row[1], row[0]) for row in rows] == [
        (100, "data_temp_SOIL"),
        (200, "f_port"),
        (300, "data_temp_SOIL"),
        (300, "f_port"),
    ]
    assert [name for name, _ in connection.cursors] == [
        "numeric_deviceid_1",
        "numeric_deviceid_2",
    ]
    assert all(cursor.itersize == 20_000 for _, cursor in connection.cursors)
    assert all(cursor.closed for _, cursor in connection.cursors)
