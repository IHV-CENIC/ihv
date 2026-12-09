"""Regression coverage for shared ThingsBoard telemetry batching and writes."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError

import pytest

from sensors.thingsboard import thingsboard_device_telemetry
from sensors.thingsboard import thingsboard_telemetry_batches
from sensors.thingsboard import thingsboard_telemetry_writes
from sensors.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from sensors.thingsboard.thingsboard_telemetry_writes import write_device_batch


def test_batches_preserve_order_and_accept_an_empty_record_set() -> None:
    """Partition records without reordering or emitting an empty request."""

    records = [{"ts": index, "values": {"value": index}} for index in range(5)]

    assert list(iter_telemetry_batches(records, 2)) == [
        records[0:2],
        records[2:4],
        records[4:5],
    ]
    assert list(iter_telemetry_batches([], 2)) == []


@pytest.mark.parametrize("batch_size", [0, -1])
def test_batches_reject_non_positive_sizes(batch_size: int) -> None:
    """Fail before a transport can submit an invalid request partition."""

    with pytest.raises(ValueError, match="batch_size must be positive"):
        list(iter_telemetry_batches([], batch_size))


def test_write_batch_retries_a_transient_http_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retry a failed write with bounded exponential delay before marking it durable."""

    attempts = 0
    delays: list[float] = []
    errors: list[HTTPError] = []
    requests: list[tuple[object, object, object]] = []

    def fake_request(*_args: object, **kwargs: object) -> None:
        nonlocal attempts
        attempts += 1
        requests.append((kwargs["path"], kwargs["method"], kwargs["payload"]))
        if attempts == 1:
            error = HTTPError(
                "https://thingsboard.invalid",
                500,
                "error",
                {},
                BytesIO(),
            )
            errors.append(error)
            raise error

    monkeypatch.setattr(thingsboard_telemetry_writes, "_session_request", fake_request)

    batch = [{"ts": 1, "values": {"gustWindSpeed": 1.0}}]
    retries, failure = write_device_batch(
        object(),
        "device-1",
        batch,
        max_attempts=3,
        retry_delay_seconds=2,
        sleep=delays.append,
    )

    assert retries == 1
    assert failure is None
    assert attempts == 2
    path = "/api/plugins/telemetry/DEVICE/device-1/timeseries/ANY"
    assert requests == [(path, "POST", batch), (path, "POST", batch)]
    assert delays == [2]
    assert errors[0].closed


def test_write_batch_reports_the_terminal_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Preserve the final write error after the configured retry bound is exhausted."""

    errors: list[HTTPError] = []

    def fake_request(*_args: object, **_kwargs: object) -> None:
        error = HTTPError(
            "https://thingsboard.invalid",
            503,
            "unavailable",
            {},
            BytesIO(),
        )
        errors.append(error)
        raise error

    monkeypatch.setattr(thingsboard_telemetry_writes, "_session_request", fake_request)

    retries, failure = write_device_batch(
        object(),
        "device-1",
        [{"ts": 1, "values": {"gustWindSpeed": 1.0}}],
        max_attempts=2,
        retry_delay_seconds=0,
        sleep=lambda _: None,
    )

    assert retries == 1
    assert failure == "HTTPError: HTTP Error 503: unavailable"
    assert all(error.closed for error in errors)


def test_device_batch_default_policy_tries_three_times(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Callers that pass no policy get three attempts with 1 and 2 second waits."""

    attempts = 0
    delays: list[float] = []

    def fake_request(*_args: object, **_kwargs: object) -> None:
        nonlocal attempts
        attempts += 1
        raise OSError("connection reset")

    monkeypatch.setattr(thingsboard_telemetry_writes, "_session_request", fake_request)

    retries, failure = write_device_batch(
        object(), "device-1", [{"ts": 1, "values": {"a": 1}}], sleep=delays.append
    )

    assert (attempts, retries, delays) == (3, 2, [1.0, 2.0])
    assert failure == "OSError: connection reset"


def test_device_telemetry_writes_batches_in_order_and_stops_after_a_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Send each batch to the device path, and send no batch after a failed one."""

    sent = []
    outcomes = iter([(0, None), (2, "HTTPError: 503")])

    def write(_session, device_id, batch, *, max_attempts, retry_delay_seconds):
        sent.append(
            (device_id, [record["ts"] for record in batch], max_attempts, retry_delay_seconds)
        )
        return next(outcomes)

    monkeypatch.setattr(thingsboard_telemetry_writes, "write_device_batch", write)
    records = [{"ts": ts, "values": {"a": 1}} for ts in range(5)]

    results = list(
        thingsboard_telemetry_writes.write_device_telemetry(
            "session", "device-1", records, batch_size=2
        )
    )

    assert sent == [("device-1", [0, 1], 3, 1.0), ("device-1", [2, 3], 3, 1.0)]
    assert [(len(item.batch), item.retries, item.failure) for item in results] == [
        (2, 0, None),
        (2, 2, "HTTPError: 503"),
    ]


def test_planned_device_telemetry_counts_only_what_landed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed batch stops the run, and the report keeps the earlier counts."""

    devices = []
    outcomes = iter([(1, None), (0, "denied")])

    def write(_session, device_id, batch, *, max_attempts, retry_delay_seconds):
        del batch, max_attempts, retry_delay_seconds
        devices.append(device_id)
        return next(outcomes)

    monkeypatch.setattr(thingsboard_telemetry_writes, "write_device_batch", write)
    report = {
        "write_retry_count": 0,
        "write_failure": None,
        "written_record_count": 0,
        "written_value_count": 0,
    }
    writes = {
        "device-1": [{"ts": 1, "values": {"a": 1, "b": 2}}],
        "device-2": [{"ts": 2, "values": {"a": 3}}],
        "device-3": [{"ts": 3, "values": {"a": 4}}],
    }

    thingsboard_telemetry_writes.write_planned_device_telemetry("session", writes, report)

    assert devices == ["device-1", "device-2"]
    assert report == {
        "write_retry_count": 1,
        "write_failure": "denied",
        "written_record_count": 1,
        "written_value_count": 2,
    }


def test_transports_do_not_restore_batch_partitioning_or_exports() -> None:
    """Keep slicing policy on its pure direct owner instead of either HTTP transport."""

    device_source = Path(thingsboard_device_telemetry.__file__).read_text(encoding="utf-8")
    authenticated_source = Path(thingsboard_telemetry_writes.__file__).read_text(
        encoding="utf-8"
    )

    assert thingsboard_telemetry_batches.__all__ == ["iter_telemetry_batches"]
    assert thingsboard_device_telemetry.__all__ == ["upload_telemetry"]
    assert thingsboard_telemetry_writes.__all__ == [
        "TelemetryBatchWrite",
        "write_device_batch",
        "write_device_telemetry",
        "write_planned_device_telemetry",
    ]
    assert "def batches(" not in device_source
    assert "def batches(" not in authenticated_source
    assert "thingsboard_telemetry_batches import" in device_source
    assert "thingsboard_transport import api_request" in device_source
    assert "def _post_json(" not in device_source
    assert "urlopen" not in device_source
