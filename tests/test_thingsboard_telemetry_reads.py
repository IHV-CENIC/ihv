"""Regression coverage for direct ThingsBoard snapshot and window read owners."""

from __future__ import annotations

from importlib.util import find_spec
from urllib.parse import parse_qs, urlsplit

import pytest

from sensors.thingsboard import (
    thingsboard_telemetry_snapshot_reads,
    thingsboard_telemetry_window_reads,
)
from sensors.thingsboard.thingsboard_telemetry_window_reads import (
    fetch_complete_timeseries_rows,
    inclusive_time_ranges,
    timeseries_path,
)


def test_timeseries_read_windows_are_complete_and_non_overlapping() -> None:
    """Keep resumable read windows inclusive without duplicate boundary timestamps."""

    assert list(inclusive_time_ranges(10, 20, 4)) == [
        (10, 13),
        (14, 17),
        (18, 20),
    ]
    assert list(inclusive_time_ranges(20, 10, 4)) == []
    with pytest.raises(ValueError, match="max_window_ms must be positive"):
        list(inclusive_time_ranges(10, 20, 0))


def test_timeseries_path_supports_raw_and_aggregated_queries() -> None:
    """Keep device identity and optional aggregation fields in the direct query owner."""

    raw_path = timeseries_path(
        device_id="device-1",
        keys=("raw", "temperature"),
        start_ts=10,
        end_ts=20,
        limit=25,
    )
    aggregate_path = timeseries_path(
        device_id="device-2",
        keys=("temperature",),
        start_ts=100,
        end_ts=200,
        interval_ms=101,
        limit=1,
        aggregation="AVG",
    )

    assert "DEVICE/device-1/values/timeseries" in raw_path
    assert "keys=raw%2Ctemperature" in raw_path
    assert "agg=NONE" in raw_path
    assert "startTs=9" in raw_path
    assert "endTs=21" in raw_path
    assert "limit=27" in raw_path
    assert "interval=" not in raw_path
    assert "DEVICE/device-2/values/timeseries" in aggregate_path
    assert "interval=101" in aggregate_path
    assert "agg=AVG" in aggregate_path
    assert "startTs=100" in aggregate_path
    assert "endTs=200" in aggregate_path
    assert "limit=1" in aggregate_path


def test_exact_point_read_keeps_only_the_stored_point(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Recover a stored point when ThingsBoard rejects equal query bounds."""

    source = [
        {"ts": 999, "value": "before"},
        {"ts": 1000, "value": "stored"},
        {"ts": 1001, "value": "after"},
    ]

    def fake_request(*_args: object, **kwargs: object) -> object:
        query = parse_qs(urlsplit(str(kwargs["path"])).query)
        start = int(query["startTs"][0])
        end = int(query["endTs"][0])
        limit = int(query["limit"][0])
        if start == end:
            return {"f_cnt": []}
        return {"f_cnt": [row for row in source if start <= row["ts"] <= end][:limit]}

    monkeypatch.setattr(thingsboard_telemetry_window_reads, "_session_request", fake_request)

    assert thingsboard_telemetry_window_reads.fetch_timeseries_rows(
        object(),
        device_id="device-1",
        keys=("f_cnt",),
        start_ts=1000,
        end_ts=1000,
        limit=1,
    ) == {"f_cnt": [{"ts": 1000, "value": "stored"}]}


def test_raw_read_includes_both_bounds_without_neighbor_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep an inclusive interval when the server omits its query endpoints."""

    source = [{"ts": ts, "value": str(ts)} for ts in (9, 10, 15, 20, 21)]

    def fake_request(*_args: object, **kwargs: object) -> object:
        query = parse_qs(urlsplit(str(kwargs["path"])).query)
        start = int(query["startTs"][0])
        end = int(query["endTs"][0])
        limit = int(query["limit"][0])
        return {"key": [row for row in source if start < row["ts"] < end][:limit]}

    monkeypatch.setattr(thingsboard_telemetry_window_reads, "_session_request", fake_request)

    assert thingsboard_telemetry_window_reads.fetch_timeseries(
        object(),
        device_id="device-1",
        keys=("key",),
        start_ts=10,
        end_ts=20,
        limit=3,
    ) == {
        "key": [
            {"ts": 10, "value": "10"},
            {"ts": 15, "value": "15"},
            {"ts": 20, "value": "20"},
        ]
    }


def test_timeseries_read_owner_normalizes_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dispatch the GET request and discard malformed response collections."""

    requests: list[dict[str, object]] = []

    def fake_request(*_args: object, **kwargs: object) -> object:
        requests.append(kwargs)
        return {
            "raw": [{"ts": 10, "value": "packet"}, "invalid"],
            "temperature": "not-a-row-list",
        }

    monkeypatch.setattr(thingsboard_telemetry_window_reads, "_session_request", fake_request)

    rows = thingsboard_telemetry_window_reads.fetch_timeseries_rows(
        object(),
        device_id="device-1",
        keys=("raw", "temperature"),
        start_ts=10,
        end_ts=20,
        limit=25,
    )

    assert rows == {"raw": [{"ts": 10, "value": "packet"}]}
    assert requests[0]["method"] == "GET"
    assert "DEVICE/device-1/values/timeseries" in str(requests[0]["path"])


def test_timeseries_read_owner_fetches_keys_and_latest_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep key discovery and latest-value normalization with other telemetry reads."""

    paths: list[str] = []

    def fake_request(*_args: object, **kwargs: object) -> object:
        path = str(kwargs["path"])
        paths.append(path)
        if path.endswith("/keys/timeseries"):
            return ["temperature", 7, "humidity"]
        return {
            "data_FIRMWARE_VERSION": [{"ts": 1, "value": "1.3.2"}],
            "missing": [{"ts": 2, "value": None}],
        }

    monkeypatch.setattr(
        thingsboard_telemetry_snapshot_reads,
        "_session_list_request",
        fake_request,
    )
    monkeypatch.setattr(
        thingsboard_telemetry_snapshot_reads,
        "_session_object_request",
        fake_request,
    )

    assert thingsboard_telemetry_snapshot_reads.fetch_timeseries_keys(
        object(), device_id="device-1"
    ) == ["humidity", "temperature"]
    assert thingsboard_telemetry_snapshot_reads.fetch_latest_timeseries_values(
        object(),
        device_id="device-1",
        keys=("data_FIRMWARE_VERSION", "missing"),
    ) == {"data_FIRMWARE_VERSION": "1.3.2"}
    assert paths == [
        "/api/plugins/telemetry/DEVICE/device-1/keys/timeseries",
        "/api/plugins/telemetry/DEVICE/device-1/values/timeseries?"
        "keys=data_FIRMWARE_VERSION%2Cmissing&useStrictDataTypes=true",
    ]


def test_timeseries_row_reader_rejects_a_non_object_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fail explicitly when a row-oriented workflow receives no response object."""

    monkeypatch.setattr(
        thingsboard_telemetry_window_reads,
        "_session_request",
        lambda *_args, **_kwargs: None,
    )

    with pytest.raises(ValueError, match="timeseries response is not an object"):
        thingsboard_telemetry_window_reads.fetch_timeseries_rows(
            object(),
            device_id="device-1",
            keys=("raw",),
            start_ts=10,
            end_ts=20,
            limit=25,
        )


def test_complete_row_reader_splits_saturated_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read every requested key after a per-key API limit is reached."""

    source = {
        "soil": [{"ts": ts, "value": str(ts)} for ts in (10, 11, 12, 13)],
        "battery": [{"ts": 12, "value": "3.4"}],
    }
    requested: list[tuple[int, int]] = []

    def fake_request(*_args: object, **kwargs: object) -> object:
        query = parse_qs(urlsplit(str(kwargs["path"])).query)
        start = int(query["startTs"][0])
        end = int(query["endTs"][0])
        limit = int(query["limit"][0])
        requested.append((start, end))
        return {
            key: [row for row in rows if start < row["ts"] < end][:limit]
            for key, rows in source.items()
        }

    monkeypatch.setattr(thingsboard_telemetry_window_reads, "_session_request", fake_request)

    result = fetch_complete_timeseries_rows(
        object(),
        device_id="device-1",
        keys=("soil", "battery"),
        start_ts=10,
        end_ts=13,
        limit=2,
    )

    assert result == source
    assert len(requested) > 1


def test_complete_row_reader_fails_on_saturated_single_millisecond(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject a window that cannot be split below the server's row cap."""

    monkeypatch.setattr(
        thingsboard_telemetry_window_reads,
        "fetch_timeseries_rows",
        lambda *_args, **_kwargs: {
            "soil": [{"ts": 10, "value": "1"}, {"ts": 10, "value": "2"}]
        },
    )

    with pytest.raises(ValueError, match="row limit reached at 10 milliseconds"):
        fetch_complete_timeseries_rows(
            object(),
            device_id="device-1",
            keys=("soil",),
            start_ts=10,
            end_ts=10,
            limit=2,
        )


def test_timeseries_read_owners_export_only_their_direct_contracts() -> None:
    """Keep snapshot and window contracts separate and the retired mixed owner absent."""

    assert thingsboard_telemetry_snapshot_reads.__all__ == [
        "fetch_latest_timeseries_values",
        "fetch_timeseries_keys",
    ]
    assert thingsboard_telemetry_window_reads.__all__ == [
        "fetch_complete_timeseries_rows",
        "fetch_timeseries",
        "fetch_timeseries_rows",
        "inclusive_time_ranges",
        "timeseries_path",
    ]
    assert not hasattr(thingsboard_telemetry_snapshot_reads, "fetch_timeseries_rows")
    assert not hasattr(thingsboard_telemetry_window_reads, "fetch_timeseries_keys")
    assert find_spec("sensors.thingsboard.thingsboard_telemetry_reads") is None
