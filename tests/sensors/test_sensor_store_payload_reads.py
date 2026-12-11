"""Shared sensor-store payload read contract regressions."""

from collections.abc import Iterable, Iterator
from typing import Any

import pytest

from sensors.reconciliation import sensor_store_payload_reads


class _Cursor:
    """Return each staged result set in turn and record every execution."""

    def __init__(self, results: Iterable[Iterable[tuple[Any, ...]]]) -> None:
        self._results = iter(results)
        self.rows: list[tuple[Any, ...]] = []
        self.executions: list[tuple[str, object | None]] = []

    def __enter__(self) -> "_Cursor":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, statement: str, parameters: object | None = None) -> None:
        self.executions.append((statement, parameters))
        self.rows = list(next(self._results))

    def __iter__(self) -> Iterator[tuple[Any, ...]]:
        return iter(self.rows)

    def fetchall(self) -> list[tuple[Any, ...]]:
        return list(self.rows)


class _Connection:
    """Hand out one cursor holding the staged result sets."""

    def __init__(self, results: Iterable[Iterable[tuple[Any, ...]]]) -> None:
        self.cursor_value = _Cursor(results)

    def cursor(self) -> _Cursor:
        return self.cursor_value


def test_payload_key_policy_preserves_cross_store_aliases() -> None:
    """Map each store's payload key to one canonical name, and keep its raw aliases."""

    assert sensor_store_payload_reads.canonical_thingsboard_payload_key("data_sum") == (
        "data_data_sum"
    )
    assert sensor_store_payload_reads.canonical_thingsboard_payload_key("data_temp") == (
        "data_temp"
    )
    assert sensor_store_payload_reads.canonical_postgres_payload_key("sum") == "data_data_sum"
    assert sensor_store_payload_reads.canonical_postgres_payload_key("temp") == "data_temp"
    assert sensor_store_payload_reads.postgres_payload_raw_keys("data_data_sum") == (
        "sum",
        "data_sum",
    )
    assert sensor_store_payload_reads.postgres_payload_raw_keys("data_temp") == ("temp",)
    with pytest.raises(ValueError, match="not canonical"):
        sensor_store_payload_reads.postgres_payload_raw_keys("temp")


def test_thingsboard_payload_values_use_selected_keys_and_frame_identity() -> None:
    """Read only the selected ThingsBoard keys, and key each value by frame identity."""

    connection = _Connection(
        [
            [(1, "data_sum"), (2, "data_temp"), (3, "data_unused")],
            [
                (1_000, 42, "data_sum", "s:3:abc"),
                (1_000, 42, "data_sum", "s:3:abc"),
                (1_000, 42, "data_temp", "n:21.5"),
                (1_001, 43, "data_temp", None),
            ],
        ]
    )

    values = sensor_store_payload_reads.read_thingsboard_payload_values(
        connection,
        device_id="device-id",
        frame_counter_key=7,
        canonical_keys={"data_data_sum", "data_temp"},
        start_ms=900,
        end_ms=1_100,
    )

    assert values == {
        "data_data_sum": {(1_000, 42): ["s:3:abc", "s:3:abc"]},
        "data_temp": {(1_000, 42): ["n:21.5"]},
    }
    assert connection.cursor_value.executions[-1][1] == (
        7,
        "device-id",
        900,
        1_100,
        [1, 2],
    )


def test_postgres_payload_values_expand_aliases_and_keep_frame_identity() -> None:
    """Expand each Postgres alias to its canonical key, and keep the frame identity."""

    connection = _Connection(
        [
            [
                (1_000, 42, "sum", "s:3:abc"),
                (1_000, 42, "data_sum", "s:3:abc"),
                (1_000, 42, "temp", "n:21.5"),
                (1_001, 43, "data_sum", "s:3:def"),
                (1_001, 43, "temp", None),
            ]
        ]
    )

    values = sensor_store_payload_reads.read_postgres_payload_values(
        connection,
        dev_eui="01020304",
        canonical_keys={"data_data_sum", "data_temp"},
        start_ms=900,
        end_ms=1_100,
    )

    assert values == {
        "data_data_sum": {
            (1_000, 42): ["s:3:abc", "s:3:abc"],
            (1_001, 43): ["s:3:def"],
        },
        "data_temp": {(1_000, 42): ["n:21.5"], (1_001, 43): ["None"]},
    }
    assert connection.cursor_value.executions[-1][1] == (
        "01020304",
        900_000_000,
        1_100_000_000,
        ["data_sum", "sum", "temp"],
    )


def test_payload_digest_reads_project_store_results() -> None:
    """Project each store's digest read into one key, count, and digest triple."""

    thingsboard = _Connection(
        [
            [(1, "data_temp"), (2, "data_sum")],
            [("data_temp", 2, "tb-digest")],
        ]
    )
    postgres = _Connection([[("data_temp", 2, "pg-digest")]])

    assert sensor_store_payload_reads.read_thingsboard_payload_digests(
        thingsboard,
        device_id="device-id",
        frame_counter_key=7,
        start_ms=900,
        end_ms=1_100,
    ) == {"data_temp": {"value_count": 2, "frame_value_multiset_md5": "tb-digest"}}
    assert sensor_store_payload_reads.read_postgres_payload_digests(
        postgres,
        dev_eui="01020304",
        start_ms=900,
        end_ms=1_100,
    ) == {"data_temp": {"value_count": 2, "frame_value_multiset_md5": "pg-digest"}}
