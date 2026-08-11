"""Regression coverage for PurpleAir sink identity and private runtime provisioning."""

from __future__ import annotations

import json
from pathlib import Path
import stat
import sys

import pytest

from dashboard.influxdb.influxdb_common import InfluxRequestContext
from dashboard.purpleair import (
    environment,
    influxdb_authorization,
    provision,
    thingsboard_device,
)
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession
from dashboard.thingsboard import thingsboard_reference_device as reference_device


def _influx_context() -> InfluxRequestContext:
    """Return a representative authenticated InfluxDB request contract."""

    return InfluxRequestContext(
        base_url="https://influx.example.test",
        config={"org": "IHV", "org_id": "org-1"},
        headers={"Cookie": "session=secret"},
        auth_mode="session",
        ssl_context=None,
    )


def test_influx_authorization_reuses_exact_bucket_write_token(monkeypatch) -> None:
    """Keep provisioning idempotent when the scoped active token is recoverable."""

    monkeypatch.setattr(
        influxdb_authorization,
        "api_get_json",
        lambda *_: {
            "authorizations": [
                {
                    "description": influxdb_authorization.AUTHORIZATION_DESCRIPTION,
                    "status": "active",
                    "token": "collector-token",
                    "permissions": [
                        {
                            "action": "write",
                            "resource": {"id": "bucket-1", "type": "buckets"},
                        }
                    ],
                }
            ]
        },
    )
    monkeypatch.setattr(
        influxdb_authorization,
        "_post_json",
        lambda *_args, **_kwargs: pytest.fail("existing token should be reused"),
    )

    assert influxdb_authorization.ensure_bucket_write_token(
        _influx_context(), org_id="org-1", bucket_id="bucket-1"
    ) == ("collector-token", False)


def test_influx_authorization_creates_only_bucket_write_permission(monkeypatch) -> None:
    """Create no broader InfluxDB permission than the collector needs."""

    posted: list[dict[str, object]] = []
    monkeypatch.setattr(
        influxdb_authorization,
        "api_get_json",
        lambda *_: {"authorizations": []},
    )

    def post_json(
        _context: InfluxRequestContext,
        path: str,
        payload: dict[str, object],
    ) -> dict[str, object]:
        posted.append({"path": path, "payload": payload})
        return {**payload, "token": "new-token"}

    monkeypatch.setattr(influxdb_authorization, "_post_json", post_json)

    token, created = influxdb_authorization.ensure_bucket_write_token(
        _influx_context(), org_id="org-1", bucket_id="bucket-1"
    )

    assert (token, created) == ("new-token", True)
    assert posted == [
        {
            "path": "/api/v2/authorizations",
            "payload": {
                "description": influxdb_authorization.AUTHORIZATION_DESCRIPTION,
                "orgID": "org-1",
                "permissions": [
                    {
                        "action": "write",
                        "resource": {"id": "bucket-1", "type": "buckets"},
                    }
                ],
            },
        }
    ]


def test_private_environment_is_kubernetes_safe_and_mode_0600(tmp_path: Path) -> None:
    """Protect sink tokens while preserving Kubernetes env-file values exactly."""

    output = tmp_path / "purpleair.env"
    provision._write_private_environment(
        output,
        {"TOKEN": "contains spaces'$", "PLAIN": "value"},
    )

    assert output.read_text() == "TOKEN=contains spaces'$\nPLAIN=value\n"
    assert stat.S_IMODE(output.stat().st_mode) == 0o600


def test_private_environment_rejects_multiline_values(tmp_path: Path) -> None:
    """Keep one assignment from injecting additional Secret keys."""

    with pytest.raises(ValueError, match="line break or NUL"):
        provision._write_private_environment(
            tmp_path / "purpleair.env",
            {"TOKEN": "first\nINJECTED=second"},
        )


def test_bucket_id_resolves_exact_live_bucket(monkeypatch) -> None:
    """Do not depend on a manually copied bucket ID in the operator config."""

    calls: list[str] = []
    monkeypatch.setattr(
        provision,
        "api_get_json",
        lambda _context, path: (
            calls.append(path) or {"buckets": [{"name": "ihv", "id": "bucket-1"}]}
        ),
    )

    assert (
        provision._bucket_id(_influx_context(), org_id="org-1", bucket_name="ihv")
        == "bucket-1"
    )
    assert calls == ["/api/v2/buckets?orgID=org-1&name=ihv"]


def test_local_environment_loader_reads_only_literal_assignments(tmp_path: Path) -> None:
    """Do not shell-evaluate unrelated values in the shared environment file."""

    env_file = tmp_path / ".env"
    env_file.write_text(
        "UNRELATED=contains unquoted spaces\n"
        "export PURPLEAIR_API_KEY='purpleair-key'\n"
        "ANOTHER=$(must-not-run)\n"
    )

    assert environment.load_environment_value(env_file, "PURPLEAIR_API_KEY") == "purpleair-key"
    assert (
        environment.load_environment_file(env_file)["UNRELATED"] == "contains unquoted spaces"
    )


def test_thingsboard_device_provisioning_contract(monkeypatch) -> None:
    """Create and annotate the exact dedicated air-quality device."""

    assert thingsboard_device.__all__ == [
        "DEVICE_PROFILE",
        "SENSOR_INDEX",
        "server_attributes",
    ]
    for lifecycle_name in (
        "access_token",
        "create_device",
        "device_id",
        "ensure_device",
        "ensure_public",
        "find_device",
        "update_attributes",
    ):
        assert lifecycle_name not in thingsboard_device.__dict__

    calls: list[tuple[str, str, object]] = []
    session = ThingsBoardSession(
        base_url="https://thingsboard.example.test",
        headers={"X-Authorization": "Bearer token"},
        ssl_context=None,
        auth_mode="test",
        has_refresh_token=False,
    )

    def request(
        _session: ThingsBoardSession,
        *,
        path: str,
        method: str,
        payload: object = None,
    ) -> object:
        calls.append((path, method, payload))
        if path.startswith("/api/tenant/devices"):
            return None
        if path == "/api/device":
            return {
                "id": {"id": "device-1"},
                "name": thingsboard_device.DEVICE_PROFILE.name,
            }
        if path.endswith("/credentials"):
            return {"credentialsType": "ACCESS_TOKEN", "credentialsId": "device-token"}
        return None

    monkeypatch.setattr(reference_device, "session_request", request)

    device, created = reference_device.ensure_device(
        session,
        profile=thingsboard_device.DEVICE_PROFILE,
    )
    current_id = reference_device.device_id(device)
    reference_device.update_server_attributes(
        session,
        current_device_id=current_id,
        attributes=thingsboard_device.server_attributes("http://192.168.1.32/json"),
    )

    assert created is True
    assert current_id == "device-1"
    assert (
        reference_device.access_token(session, current_device_id=current_id) == "device-token"
    )
    create_payload = calls[1][2]
    assert isinstance(create_payload, dict)
    assert create_payload["type"] == "air-quality"
    attributes = calls[2][2]
    assert isinstance(attributes, dict)
    assert attributes["purpleAirSensorIndex"] == "286076"

    for consumer_path in (
        "dashboard/purpleair/compare_atmos41.py",
        "dashboard/purpleair/dashboard_provisioning.py",
        "dashboard/purpleair/historical_live_tail.py",
        "dashboard/purpleair/provision.py",
        "dashboard/purpleair/verify_historical.py",
    ):
        source = Path(consumer_path).read_text(encoding="utf-8")
        assert "thingsboard_reference_device as _reference_device" in source


def test_thingsboard_device_public_assignment_is_explicit_and_idempotent(
    monkeypatch,
) -> None:
    """Publish the PurpleAir device once so anonymous dashboard widgets can read it."""

    calls: list[tuple[str, str]] = []
    responses = iter(({"customerIsPublic": False}, None, {"customerIsPublic": True}))

    def request(
        _session: ThingsBoardSession,
        *,
        path: str,
        method: str,
        payload: object = None,
    ) -> object:
        assert payload is None
        calls.append((path, method))
        return next(responses)

    monkeypatch.setattr(reference_device, "session_request", request)
    session = ThingsBoardSession(
        base_url="https://thingsboard.example.test",
        headers={},
        ssl_context=None,
        auth_mode="test",
        has_refresh_token=False,
    )

    assert (
        reference_device.ensure_device_public(
            session,
            current_device_id="device-1",
        )
        is True
    )
    assert (
        reference_device.ensure_device_public(
            session,
            current_device_id="device-1",
        )
        is False
    )
    assert calls == [
        ("/api/device/info/device-1", "GET"),
        ("/api/customer/public/device/device-1", "POST"),
        ("/api/device/info/device-1", "GET"),
    ]


def test_provision_dry_run_does_not_load_credentials(monkeypatch, capsys) -> None:
    """Keep the default command side-effect free and credential independent."""

    monkeypatch.setattr(
        provision,
        "load_authenticated_session",
        lambda *_: pytest.fail("dry-run must not load ThingsBoard credentials"),
    )
    monkeypatch.setattr(sys, "argv", ["purpleair-provision"])

    assert provision.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["apply"] is False
    assert report["deviceName"] == "PurpleAir IHV"
