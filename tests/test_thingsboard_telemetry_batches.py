"""Regression coverage for pure ThingsBoard telemetry batch partitioning."""

from __future__ import annotations

from pathlib import Path

import pytest

from dashboard.thingsboard import thingsboard_device_telemetry
from dashboard.thingsboard import thingsboard_telemetry_batches
from dashboard.thingsboard import thingsboard_telemetry_writes
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches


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
