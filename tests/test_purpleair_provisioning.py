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
    environment.write_private_environment_file(
        output,
        {"TOKEN": "contains spaces'$", "PLAIN": "value"},
    )

    assert output.read_text() == "TOKEN=contains spaces'$\nPLAIN=value\n"
    assert stat.S_IMODE(output.stat().st_mode) == 0o600


def test_private_environment_rejects_multiline_values(tmp_path: Path) -> None:
    """Keep one assignment from injecting additional Secret keys."""

    with pytest.raises(ValueError, match="line break or NUL"):
        environment.write_private_environment_file(
            tmp_path / "purpleair.env",
            {"TOKEN": "first\nINJECTED=second"},
        )


def test_environment_io_is_direct_without_provisioning_exports() -> None:
    """Keep literal parsing and private persistence on the environment owner."""

    assert environment.__all__ == [
        "load_environment_file",
        "load_environment_value",
        "write_private_environment_file",
    ]
    assert not hasattr(provision, "_write_private_environment")
    assert not hasattr(provision, "write_private_environment_file")
    provision_source = Path(provision.__file__).read_text(encoding="utf-8")
    environment_source = Path(environment.__file__).read_text(encoding="utf-8")
    assert "environment import (" in provision_source
    assert (
        "write_private_environment_file as _write_private_environment_file" in provision_source
    )
    assert "_write_private_environment_file(" in provision_source
    assert "def write_private_environment_file(" not in provision_source
    assert "load_authenticated_session" not in environment_source
    assert "ensure_bucket_write_token" not in environment_source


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


def test_thingsboard_device_profile_and_consumers_are_source_specific() -> None:
    """Keep only PurpleAir identity, attributes, and consumer bindings in this suite."""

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

    assert thingsboard_device.DEVICE_PROFILE.name == "PurpleAir IHV"
    assert thingsboard_device.DEVICE_PROFILE.device_type == "air-quality"
    attributes = thingsboard_device.server_attributes("http://192.168.1.32/json")
    assert attributes["purpleAirSensorIndex"] == "286076"
    assert attributes["localEndpoint"] == "http://192.168.1.32/json"

    for consumer_path in (
        "dashboard/purpleair/compare_atmos41.py",
        "dashboard/purpleair/dashboard_provisioning.py",
        "dashboard/purpleair/historical_live_tail.py",
        "dashboard/purpleair/provision.py",
        "dashboard/purpleair/verify_historical.py",
    ):
        source = Path(consumer_path).read_text(encoding="utf-8")
        assert "thingsboard_reference_device as _reference_device" in source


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
