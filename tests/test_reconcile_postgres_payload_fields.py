"""Matched-packet decoded-field reconciliation regressions."""

import pytest

from dashboard.chirpstack import postgres_payload_repair_plan
from dashboard.chirpstack import reconcile_postgres_payload_fields as reconciler
from dashboard.chirpstack.postgres_payload_repair_plan import missing_thingsboard_values
from dashboard.chirpstack.reconcile_postgres_payload_fields import (
    _read_scalar_postgres_rows,
)
from dashboard.chirpstack.sensor_store_frame_identity import FrameIdentity
from dashboard.chirpstack.sensor_store_frame_reads import read_thingsboard_frames


class _Cursor:
    """Return staged rows and keep the last query with its parameters."""

    def __init__(self, rows: list[tuple[object, ...]]) -> None:
        self.rows = rows
        self.query = ""
        self.params: tuple[object, ...] = ()

    def __enter__(self) -> "_Cursor":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, query: str, params: tuple[object, ...]) -> None:
        self.query = query
        self.params = params

    def __iter__(self):  # type: ignore[no-untyped-def]
        return iter(self.rows)


class _Connection:
    """Hand out one cursor so a test can read the query it received."""

    def __init__(self, rows: list[tuple[object, ...]]) -> None:
        self.cursor_instance = _Cursor(rows)

    def cursor(self) -> _Cursor:
        return self.cursor_instance


def test_missing_thingsboard_values_uses_matched_sink_timestamp() -> None:
    """Write a missing value at the matched ThingsBoard timestamp, not the Postgres one."""

    records, conflicts = missing_thingsboard_values(
        [
            (
                FrameIdentity(1_000, 42),
                FrameIdentity(980, 42),
            )
        ],
        postgres_objects={980: {"temperature": 21.5, "battery": 3.4}},
        thingsboard_values={(1_000, "data_battery"): 3.4},
        keys=["data_battery", "data_temperature"],
    )

    assert records == [{"ts": 1_000, "values": {"data_temperature": 21.5}}]
    assert conflicts == []


def test_missing_thingsboard_values_rejects_existing_conflict() -> None:
    """Report a conflict and write nothing when ThingsBoard already holds a value."""

    records, conflicts = missing_thingsboard_values(
        [(FrameIdentity(1_000, 42), FrameIdentity(980, 42))],
        postgres_objects={980: {"temperature": 21.5}},
        thingsboard_values={(1_000, "data_temperature"): 22.0},
        keys=["data_temperature"],
    )

    assert records == []
    assert conflicts == [
        {
            "timestamp_ms": 1_000,
            "frame_counter": 42,
            "key": "data_temperature",
            "postgres_value": 21.5,
            "thingsboard_value": 22.0,
        }
    ]


def test_postgres_authoritative_keys_require_a_strict_value_count_advantage() -> None:
    """Treat Postgres as authoritative only for a key where it holds strictly more values."""

    report = {
        "decoded_payload_mismatches": [
            {
                "key": "data_temperature",
                "influx_postgres": {"value_count": 3},
                "thingsboard": {"value_count": 2},
            },
            {
                "key": "data_humidity",
                "influx_postgres": {"value_count": 2},
                "thingsboard": {"value_count": 2},
            },
            {
                "key": "data_battery",
                "influx_postgres": {"value_count": 1},
            },
            {
                "key": "data_data_sum",
                "influx_postgres": {"value_count": 5},
                "thingsboard": {"value_count": 0},
            },
            {"key": "data_ignored", "thingsboard": {"value_count": 1}},
        ]
    }

    assert postgres_payload_repair_plan.postgres_authoritative_keys(report) == [
        "data_battery",
        "data_temperature",
    ]


def test_postgres_authoritative_keys_reject_malformed_report_entries() -> None:
    """Raise on a mismatch report whose entries are not a list of objects."""

    with pytest.raises(ValueError, match="must be a list"):
        postgres_payload_repair_plan.postgres_authoritative_keys(
            {"decoded_payload_mismatches": {}},
        )
    with pytest.raises(ValueError, match="must be an object"):
        postgres_payload_repair_plan.postgres_authoritative_keys(
            {"decoded_payload_mismatches": ["bad"]},
        )


def test_missing_frame_query_prunes_inner_timeseries_partitions() -> None:
    """Bound the inner timeseries scan by time, so Postgres prunes its partitions."""

    connection = _Connection([])

    frames = read_thingsboard_frames(
        connection,
        device_id="device-id",
        frame_counter_key=74,
        start_ms=100,
        end_ms=200,
        missing_value_key=98,
    )

    assert frames == []
    assert "value.ts >= %s AND value.ts < %s" in connection.cursor_instance.query
    assert connection.cursor_instance.params == (
        "device-id",
        74,
        100,
        200,
        98,
        100,
        200,
    )


def test_postgres_scalar_query_does_not_transfer_full_payload_objects() -> None:
    """Select one key from each payload object, instead of transferring the whole object."""

    connection = _Connection([(1_000, 42, 21.5)])

    rows = _read_scalar_postgres_rows(
        connection,
        dev_eui="aabb",
        object_key="temperature",
        start_ms=100,
        end_ms=200,
    )

    assert rows == [(1_000, 42, {"temperature": 21.5})]
    assert "object -> %s" in connection.cursor_instance.query
    assert connection.cursor_instance.params == (
        "temperature",
        "aabb",
        100_000_000,
        200_000_000,
        "temperature",
    )
    assert not hasattr(reconciler, "missing_thingsboard_values")
    assert not hasattr(reconciler, "_postgres_authoritative_keys")
