"""Catch accepted but unstored telemetry at the archive delivery interface."""

from dataclasses import replace
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from sensors.chirpstack.local_archive import delivery_sinks, thingsboard_verification
from sensors.chirpstack.local_archive.delivery_contracts import DeviceIntegrations
from sensors.chirpstack.local_archive.payloads import thingsboard_telemetry
from sensors.transport.http_transport import HttpResponse
from tests.support.chirpstack_local_archive_support import replay_item


def test_http_acceptance_does_not_settle_missing_storage(monkeypatch):
    """A timeout after HTTP acceptance must fail delivery so the ledger retries it."""
    item = replace(replay_item(), sink="thingsboard")
    integrations = DeviceIntegrations(
        variables={"ThingsBoardAccessToken": "device-token"},
        configurations={"thingsboard": {"server": "https://tb.example"}},
    )
    thingsboard_verification._named_device_id.cache_clear()
    saved = {}
    posts = []
    record = thingsboard_telemetry(item)[0]

    def read(url, **kwargs):
        if "/api/tenant/devices?" in url:
            return {"id": {"id": "device-id"}}
        if "/credentials" in url:
            return {"credentialsType": "ACCESS_TOKEN", "credentialsId": "device-token"}
        query = parse_qs(urlsplit(url).query)
        assert int(query["startTs"][0]) < record["ts"] < int(query["endTs"][0])
        return saved

    def post(url, **kwargs):
        posts.append(url)
        return HttpResponse(200, b"")

    monkeypatch.setattr(delivery_sinks.http_transport, "get_json", read)
    monkeypatch.setattr(delivery_sinks.http_transport, "post_bytes", post)
    with pytest.raises(RuntimeError, match="not stored"):
        delivery_sinks.deliver(
            item,
            integrations,
            postgres_http_path_suffix="/chirpstack-integration",
            thingsboard_api_key="read-key",
        )
    assert len(posts) == 2
    saved.update(
        {
            k: [
                {
                    "ts": record["ts"],
                    "value": str(v).lower() if isinstance(v, bool) else str(v),
                }
            ]
            for k, v in record["values"].items()
        }
    )
    assert (
        delivery_sinks.deliver(
            item,
            integrations,
            postgres_http_path_suffix="/chirpstack-integration",
            thingsboard_api_key="read-key",
        )
        is None
    )
    assert len(posts) == 2, "A delayed successful write must not be posted again"
    saved["f_cnt"][0]["ts"] += 1
    assert not thingsboard_verification.is_stored(
        item, server="https://tb.example", device_token="device-token", api_key="read-key"
    )


@pytest.mark.parametrize("source", ["0" + "1234567890" * 4 + "12345", "00123", "0000"])
def test_replay_preserves_leading_zero_numeric_text(monkeypatch, source):
    """A stored numeric form cannot settle until exact source text is also stored."""
    normalized = source.lstrip("0") or "0"
    item = replace(replay_item(), sink="thingsboard", object={"payload": source})
    integrations = DeviceIntegrations(
        variables={"ThingsBoardAccessToken": "device-token"},
        configurations={"thingsboard": {"server": "https://tb.example"}},
    )
    thingsboard_verification._named_device_id.cache_clear()
    record = thingsboard_telemetry(item)[0]
    timestamp = record["ts"]
    saved = {
        key: [{"ts": timestamp, "value": str(value)}]
        for key, value in record["values"].items()
        if key != "ihv_archive_exact_data_payload"
    }
    saved["data_payload"][0]["value"] = normalized
    posts = []

    def read(url, **kwargs):
        if "/api/tenant/devices?" in url:
            return {"id": {"id": "device-id"}}
        if "/credentials" in url:
            return {"credentialsType": "ACCESS_TOKEN", "credentialsId": "device-token"}
        return saved

    def post(url, **kwargs):
        posts.append(url)
        if url.endswith("/telemetry"):
            body = json.loads(kwargs["payload"])
            values = body[0]["values"]
            for key, value in values.items():
                stored = normalized if key == "data_payload" else str(value)
                saved[key] = [{"ts": timestamp, "value": stored}]
        return HttpResponse(200, b"")

    monkeypatch.setattr(delivery_sinks.http_transport, "get_json", read)
    monkeypatch.setattr(delivery_sinks.http_transport, "post_bytes", post)
    assert not thingsboard_verification.is_stored(
        item, server="https://tb.example", device_token="device-token", api_key="read-key"
    )
    assert (
        delivery_sinks.deliver(
            item,
            integrations,
            postgres_http_path_suffix="/chirpstack-integration",
            thingsboard_api_key="read-key",
        )
        == 200
    )
    assert len(posts) == 2
    assert saved["ihv_archive_exact_data_payload"][0]["value"] == "s:" + source
    saved["ihv_archive_exact_data_payload"][0]["value"] = "s:wrong"
    assert not thingsboard_verification.is_stored(
        item, server="https://tb.example", device_token="device-token", api_key="read-key"
    )


def test_verification_rejects_wrong_device_before_post(monkeypatch):
    """A same-name replacement device must not receive the archived event."""
    item = replace(replay_item(), sink="thingsboard")
    integrations = DeviceIntegrations(
        variables={"ThingsBoardAccessToken": "expected"},
        configurations={"thingsboard": {"server": "https://tb.example"}},
    )
    thingsboard_verification._named_device_id.cache_clear()

    def read(url, **kwargs):
        if "/api/tenant/devices?" in url:
            return {"id": {"id": "replacement"}}
        return {"credentialsType": "ACCESS_TOKEN", "credentialsId": "wrong"}

    monkeypatch.setattr(delivery_sinks.http_transport, "get_json", read)
    monkeypatch.setattr(
        delivery_sinks.http_transport,
        "post_bytes",
        lambda *a, **k: pytest.fail("Unexpected write"),
    )
    with pytest.raises(ValueError, match="identity"):
        delivery_sinks.deliver(
            item,
            integrations,
            postgres_http_path_suffix="/chirpstack-integration",
            thingsboard_api_key="read-key",
        )


def test_missing_verification_key_blocks_delivery(monkeypatch):
    """Missing read credentials cannot silently revert to HTTP-only success."""
    item = replace(replay_item(), sink="thingsboard")
    integrations = DeviceIntegrations(
        variables={"ThingsBoardAccessToken": "token"},
        configurations={"thingsboard": {"server": "https://tb.example"}},
    )
    monkeypatch.setattr(
        delivery_sinks.http_transport,
        "post_bytes",
        lambda *a, **k: pytest.fail("Unexpected write"),
    )
    with pytest.raises(delivery_sinks.MissingSinkConfiguration, match="API_KEY"):
        delivery_sinks.deliver(
            item, integrations, postgres_http_path_suffix="/chirpstack-integration"
        )


def test_renamed_device_uses_verified_stable_identity(monkeypatch):
    """A configured device ID survives a rename but still requires the same token."""
    thingsboard_verification._named_device_id.cache_clear()
    urls = []

    def read(url, **kwargs):
        urls.append(url)
        return {"credentialsType": "ACCESS_TOKEN", "credentialsId": "same-token"}

    monkeypatch.setattr(delivery_sinks.http_transport, "get_json", read)
    assert (
        thingsboard_verification._device_id(
            "https://tb.example", "old-name", "same-token", "read-key", "stable-id"
        )
        == "stable-id"
    )
    assert urls == ["https://tb.example/api/device/stable-id/credentials"]


def test_missing_storage_does_not_block_next_delivery(monkeypatch):
    """Lease each item just before use and retry a missing write independently."""
    from sensors.chirpstack.local_archive import replay
    from typing import Any, cast

    settings = replay.ReplaySettings.from_env(
        {
            "ARCHIVE_POSTGRES_DSN": "archive",
            "CHIRPSTACK_CORE_POSTGRES_DSN": "core",
            "ARCHIVE_REPLAY_ENABLED": "true",
            "ARCHIVE_THINGSBOARD_API_KEY": "read-key",
        }
    )
    first = replace(replay_item(), sink="thingsboard")
    second = replace(replay_item(), sink="influxdb")
    pending = [first, second]
    outcomes = []

    class Ledger:
        def claim_deliveries(self, limit, lease_seconds, **kwargs):
            assert limit == 1
            return [pending.pop(0)] if pending else []

        def mark_failed(self, item, error, **kwargs):
            outcomes.append(("failed", item.sink))

        def mark_delivered(self, item, **kwargs):
            outcomes.append(("delivered", item.sink))

        def summary(self):
            return {}

    class Integrations:
        def snapshot_integrations(self):
            return 1

        def device_integrations(self, dev_eui):
            return DeviceIntegrations(variables={}, configurations={})

    def deliver(item, integrations, **kwargs):
        if item.sink == "thingsboard":
            raise RuntimeError("not stored")
        return 204

    monkeypatch.setattr(replay.archive_schema, "initialize_archive_database", lambda _: None)
    monkeypatch.setattr(replay.delivery_sinks, "deliver", deliver)
    result = replay.run_once(settings, cast(Any, Ledger()), cast(Any, Integrations()))
    assert outcomes == [("failed", "thingsboard"), ("delivered", "influxdb")]
    assert result["batch"] == {"claimed": 2, "failed": 1, "delivered": 1, "blocked": 0}


def test_cached_name_does_not_cache_credential_validation(monkeypatch):
    """A rotated token must invalidate delivery even when the name lookup is cached."""
    thingsboard_verification._named_device_id.cache_clear()
    token = "original-token"

    def read(url, **kwargs):
        if "/api/tenant/devices?" in url:
            return {"id": {"id": "old-device"}}
        return {"credentialsType": "ACCESS_TOKEN", "credentialsId": token}

    monkeypatch.setattr(delivery_sinks.http_transport, "get_json", read)
    assert (
        thingsboard_verification._device_id(
            "https://tb.example", "name", "original-token", "read-key"
        )
        == "old-device"
    )
    token = "replacement-token"
    with pytest.raises(ValueError, match="identity"):
        thingsboard_verification._device_id(
            "https://tb.example", "name", "original-token", "read-key"
        )


def test_post_cutover_snapshot_keeps_current_variables_without_direct_integrations():
    """Removed direct integrations must not freeze device credentials or stable IDs."""
    from sensors.chirpstack.local_archive.delivery_contracts import (
        integration_snapshots_from_rows,
    )

    rows = [
        (
            "a8404117585fd05d",
            "application",
            {"ThingsBoardAccessToken": "rotated", "ThingsBoardDeviceId": "stable"},
            None,
            None,
        )
    ]
    assert integration_snapshots_from_rows(rows) == {
        "a8404117585fd05d": (
            "application",
            {"ThingsBoardAccessToken": "rotated", "ThingsBoardDeviceId": "stable"},
            {},
        )
    }


def test_replay_waits_for_delayed_storage_without_reposting(monkeypatch):
    """An accepted source event can become visible after the first storage read."""
    item = replace(replay_item(), sink="thingsboard")
    integrations = DeviceIntegrations(
        variables={"ThingsBoardAccessToken": "device-token"},
        configurations={"thingsboard": {"server": "https://tb.example"}},
    )
    thingsboard_verification._named_device_id.cache_clear()
    record = thingsboard_telemetry(item)[0]
    posts = []
    reads = []

    def read(url, **kwargs):
        if "/api/tenant/devices?" in url:
            return {"id": {"id": "device-id"}}
        if "/credentials" in url:
            return {"credentialsType": "ACCESS_TOKEN", "credentialsId": "device-token"}
        reads.append(url)
        if len(reads) < 3:
            return {}
        return {
            key: [{"ts": record["ts"], "value": value}]
            for key, value in record["values"].items()
        }

    def post(url, **kwargs):
        posts.append((url, json.loads(kwargs["payload"])))
        return HttpResponse(200, b"")

    monkeypatch.setattr(delivery_sinks.http_transport, "get_json", read)
    monkeypatch.setattr(delivery_sinks.http_transport, "post_bytes", post)
    status = delivery_sinks.deliver(
        item,
        integrations,
        postgres_http_path_suffix="/chirpstack-integration",
        thingsboard_api_key="read-key",
    )
    assert status == 200 and len(posts) == 2 and len(reads) == 3
    assert posts[-1][1] == thingsboard_telemetry(item)
    assert (
        delivery_sinks.deliver(
            item,
            integrations,
            postgres_http_path_suffix="/chirpstack-integration",
            thingsboard_api_key="read-key",
        )
        is None
    )
    assert len(posts) == 2


@pytest.mark.parametrize("wait_seconds", [-1, 2.1, float("inf"), float("nan")])
def test_storage_wait_rejects_unbounded_budget_before_http(monkeypatch, wait_seconds):
    """The optional storage wait cannot bypass its bound or start a request."""

    def unexpected_request(*args, **kwargs):
        raise AssertionError("Invalid wait started HTTP")

    monkeypatch.setattr(
        thingsboard_verification.http_transport, "get_json", unexpected_request
    )
    with pytest.raises(ValueError, match="storage wait"):
        thingsboard_verification.is_stored(
            replace(replay_item(), sink="thingsboard"),
            server="https://tb.example",
            device_token="device-token",
            api_key="read-key",
            wait_seconds=wait_seconds,
        )


def test_storage_poll_uses_remaining_fractional_budget(monkeypatch):
    """A storage read gets only the fractional time left in its wait budget."""
    from io import BytesIO
    from sensors.transport import http_transport

    item = replace(replay_item(), sink="thingsboard")
    record = thingsboard_telemetry(item)[0]
    rows = {
        key: [{"ts": record["ts"], "value": value}] for key, value in record["values"].items()
    }
    monkeypatch.setattr(thingsboard_verification, "_device_id", lambda *args: "device-id")
    clock = iter((0.0, 1.5))
    monkeypatch.setattr(thingsboard_verification.time, "monotonic", lambda: next(clock))
    timeouts = []

    def open_response(request, *, timeout):
        timeouts.append(timeout)
        assert request.get_method() == "GET"
        return BytesIO(json.dumps(rows).encode())

    monkeypatch.setattr(http_transport, "urlopen", open_response)
    assert thingsboard_verification.is_stored(
        item,
        server="https://tb.example",
        device_token="device-token",
        api_key="read-key",
        wait_seconds=2,
    )
    assert timeouts == [0.5]
