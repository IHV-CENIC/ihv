"""Regression coverage for ThingsBoard device-token telemetry writes."""

from __future__ import annotations

import pytest

from dashboard.thingsboard import thingsboard_device_telemetry as device_telemetry


def test_upload_uses_device_scoped_timestamped_batches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Archive records through the least-privilege ThingsBoard HTTP device API."""

    calls: list[dict[str, object]] = []
    sleeps: list[float] = []
    records = [{"ts": index, "values": {"airTemperature": float(index)}} for index in range(3)]

    def request(**kwargs: object) -> None:
        """Capture calls to the shared ThingsBoard JSON transport."""

        calls.append(dict(kwargs))

    monkeypatch.setattr(device_telemetry, "_sleep", sleeps.append)
    written = device_telemetry.upload_telemetry(
        thingsboard_url="http://thingsboard.example",
        access_token="token/with spaces",
        records=records,
        batch_size=2,
        batch_delay_seconds=0.25,
        request=request,
    )

    assert written == 3
    assert [len(call["payload"]) for call in calls] == [2, 1]
    assert {call["base_url"] for call in calls} == {"http://thingsboard.example"}
    assert {call["path"] for call in calls} == {"/api/v1/token%2Fwith%20spaces/telemetry"}
    assert {call["method"] for call in calls} == {"POST"}
    assert {call["timeout_seconds"] for call in calls} == {30}
    assert sleeps == [0.25]


def test_upload_rejects_invalid_sink_configuration_before_posting() -> None:
    """Fail closed on missing device scope or invalid batch bounds."""

    def request(**_kwargs: object) -> None:
        """Fail if invalid configuration reaches the transport."""

        pytest.fail("invalid requests must not be posted")

    with pytest.raises(ValueError, match="URL is required"):
        device_telemetry.upload_telemetry(
            thingsboard_url=" ",
            access_token="token",
            records=[],
            request=request,
        )
    with pytest.raises(ValueError, match="access token is required"):
        device_telemetry.upload_telemetry(
            thingsboard_url="https://thingsboard.example",
            access_token="",
            records=[],
            request=request,
        )
    with pytest.raises(ValueError, match="batch_size must be positive"):
        device_telemetry.upload_telemetry(
            thingsboard_url="https://thingsboard.example",
            access_token="token",
            records=[],
            batch_size=0,
            request=request,
        )
    with pytest.raises(ValueError, match="batch_delay_seconds must be non-negative"):
        device_telemetry.upload_telemetry(
            thingsboard_url="https://thingsboard.example",
            access_token="token",
            records=[],
            batch_delay_seconds=-0.1,
            request=request,
        )
