"""Regression coverage for ThingsBoard device-token telemetry writes."""

from __future__ import annotations

import pytest

from dashboard.thingsboard import thingsboard_device_telemetry as device_telemetry


def test_upload_uses_device_scoped_timestamped_batches() -> None:
    """Archive records through the least-privilege ThingsBoard HTTP device API."""

    calls: list[tuple[str, object]] = []
    records = [{"ts": index, "values": {"airTemperature": float(index)}} for index in range(3)]

    written = device_telemetry.upload_telemetry(
        thingsboard_url="http://thingsboard.example",
        access_token="token/with spaces",
        records=records,
        batch_size=2,
        post=lambda url, payload: calls.append((url, payload)),
    )

    assert written == 3
    assert [len(payload) for _, payload in calls] == [2, 1]
    assert {url for url, _ in calls} == {
        "http://thingsboard.example/api/v1/token%2Fwith%20spaces/telemetry"
    }


def test_upload_rejects_invalid_sink_configuration_before_posting() -> None:
    """Fail closed on missing device scope or invalid batch bounds."""

    def post(_url: str, _payload: object) -> None:
        """Fail if invalid configuration reaches the transport."""

        pytest.fail("invalid requests must not be posted")

    with pytest.raises(ValueError, match="URL is required"):
        device_telemetry.upload_telemetry(
            thingsboard_url=" ",
            access_token="token",
            records=[],
            post=post,
        )
    with pytest.raises(ValueError, match="access token is required"):
        device_telemetry.upload_telemetry(
            thingsboard_url="https://thingsboard.example",
            access_token="",
            records=[],
            post=post,
        )
    with pytest.raises(ValueError, match="batch_size must be positive"):
        device_telemetry.upload_telemetry(
            thingsboard_url="https://thingsboard.example",
            access_token="token",
            records=[],
            batch_size=0,
            post=post,
        )
