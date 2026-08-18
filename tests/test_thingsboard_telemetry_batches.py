"""Regression coverage for shared ThingsBoard telemetry batching and writes."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError

import pytest

from dashboard.thingsboard import thingsboard_device_telemetry
from dashboard.thingsboard import thingsboard_telemetry_batches
from dashboard.thingsboard import thingsboard_telemetry_writes
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from dashboard.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries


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

    def fake_request(*_args: object, **_kwargs: object) -> None:
        nonlocal attempts
        attempts += 1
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

    retries, failure = write_batch_with_retries(
        object(),
        path="/api/test",
        batch=[{"ts": 1, "values": {"gustWindSpeed": 1.0}}],
        max_attempts=3,
        retry_delay_seconds=2,
        sleep=delays.append,
    )

    assert retries == 1
    assert failure is None
    assert attempts == 2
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

    retries, failure = write_batch_with_retries(
        object(),
        path="/api/test",
        batch=[{"ts": 1, "values": {"gustWindSpeed": 1.0}}],
        max_attempts=2,
        retry_delay_seconds=0,
        sleep=lambda _: None,
    )

    assert retries == 1
    assert failure == "HTTPError: HTTP Error 503: unavailable"
    assert all(error.closed for error in errors)


def test_transports_do_not_restore_batch_partitioning_or_exports() -> None:
    """Keep slicing policy on its pure direct owner instead of either HTTP transport."""

    device_source = Path(thingsboard_device_telemetry.__file__).read_text(encoding="utf-8")
    authenticated_source = Path(thingsboard_telemetry_writes.__file__).read_text(
        encoding="utf-8"
    )

    assert thingsboard_telemetry_batches.__all__ == ["iter_telemetry_batches"]
    assert thingsboard_device_telemetry.__all__ == ["upload_telemetry"]
    assert thingsboard_telemetry_writes.__all__ == ["write_batch_with_retries"]
    assert "def batches(" not in device_source
    assert "def batches(" not in authenticated_source
    assert "thingsboard_telemetry_batches import" in device_source
    assert "thingsboard_transport import api_request" in device_source
    assert "def _post_json(" not in device_source
    assert "urlopen" not in device_source
