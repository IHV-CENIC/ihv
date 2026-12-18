"""Regression coverage for PurpleAir sink identity and private runtime provisioning."""

from __future__ import annotations

from io import BytesIO
import inspect
import json
from pathlib import Path
import stat
import sys
from urllib.error import HTTPError

import pytest

from sensors.influxdb.management.influxdb_auth import InfluxRequestContext
from sensors.purpleair import environment, thingsboard_device
from sensors.purpleair.provisioning import influxdb_authorization
from sensors.purpleair.provisioning import provision
from sensors.purpleair.provisioning import runtime as provisioning_runtime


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
                    "description": influxdb_authorization.COLLECTOR_AUTHORIZATION.description,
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
        "api_json_request",
        lambda *_args, **_kwargs: pytest.fail("existing token should be reused"),
    )

    assert influxdb_authorization.ensure_bucket_write_token(
        _influx_context(), org_id="org-1", bucket_id="bucket-1"
    ) == ("collector-token", False)


@pytest.mark.parametrize(
    ("authorizations", "message"),
    [
        ({}, "has no authorization list"),
        (
            [
                {
                    "description": influxdb_authorization.COLLECTOR_AUTHORIZATION.description,
                    "status": "active",
                    "token": "over-broad-token",
                    "permissions": [],
                }
            ],
            "has unexpected permissions",
        ),
        (
            [
                {
                    "description": influxdb_authorization.COLLECTOR_AUTHORIZATION.description,
                    "status": "active",
                    "token": "redacted",
                    "permissions": [
                        {
                            "action": "write",
                            "resource": {"id": "bucket-1", "type": "buckets"},
                        }
                    ],
                }
            ],
            "token cannot be recovered",
        ),
    ],
)
def test_influx_authorization_rejects_invalid_existing_contracts(
    monkeypatch,
    authorizations: object,
    message: str,
) -> None:
    """Fail closed instead of replacing a malformed or unsafe matching authorization."""

    monkeypatch.setattr(
        influxdb_authorization,
        "api_get_json",
        lambda *_: {"authorizations": authorizations},
    )
    monkeypatch.setattr(
        influxdb_authorization,
        "api_json_request",
        lambda *_args, **_kwargs: pytest.fail("invalid discovery must not create a token"),
    )

    with pytest.raises(ValueError, match=message):
        influxdb_authorization.ensure_bucket_write_token(
            _influx_context(), org_id="org-1", bucket_id="bucket-1"
        )


def test_influx_authorization_creates_only_bucket_write_permission(monkeypatch) -> None:
    """Create no broader InfluxDB permission than the collector needs."""

    posted: list[dict[str, object]] = []
    monkeypatch.setattr(
        influxdb_authorization,
        "api_get_json",
        lambda *_: {"authorizations": []},
    )

    def json_request(
        _context: InfluxRequestContext,
        path: str,
        *,
        method: str,
        payload: dict[str, object] | None = None,
    ) -> dict[str, object]:
        assert payload is not None
        posted.append({"path": path, "method": method, "payload": payload})
        return {**payload, "token": "new-token"}

    monkeypatch.setattr(influxdb_authorization, "api_json_request", json_request)

    token, created = influxdb_authorization.ensure_bucket_write_token(
        _influx_context(), org_id="org-1", bucket_id="bucket-1"
    )

    assert (token, created) == ("new-token", True)
    assert posted == [
        {
            "path": "/api/v2/authorizations",
            "method": "POST",
            "payload": {
                "description": influxdb_authorization.COLLECTOR_AUTHORIZATION.description,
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

    source = Path(influxdb_authorization.__file__).read_text(encoding="utf-8")
    assert "api_json_request" in source
    assert "def _post_json(" not in source
    assert "urlopen" not in source
    assert "Request(" not in source
    ensure_source = inspect.getsource(influxdb_authorization.ensure_bucket_write_token)
    assert "for authorization" not in ensure_source
    assert "api_json_request" not in ensure_source


def test_influx_authorization_preserves_creation_error_detail(monkeypatch) -> None:
    """Keep a bounded InfluxDB response body in the authorization-specific failure."""

    monkeypatch.setattr(
        influxdb_authorization,
        "api_get_json",
        lambda *_: {"authorizations": []},
    )

    def json_request(*_args, **_kwargs) -> dict[str, object]:
        raise HTTPError(
            "https://influx.example.test/api/v2/authorizations",
            403,
            "Forbidden",
            {},
            BytesIO(b"operator lacks write-authorizations"),
        )

    monkeypatch.setattr(influxdb_authorization, "api_json_request", json_request)

    with pytest.raises(
        ValueError,
        match="creation failed with HTTP 403: operator lacks write-authorizations",
    ):
        influxdb_authorization.ensure_bucket_write_token(
            _influx_context(), org_id="org-1", bucket_id="bucket-1"
        )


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
    command_source = Path(provision.__file__).read_text(encoding="utf-8")
    runtime_source = Path(provisioning_runtime.__file__).read_text(encoding="utf-8")
    environment_source = Path(environment.__file__).read_text(encoding="utf-8")
    assert "write_private_environment_file" not in command_source
    assert "environment import (" in runtime_source
    assert (
        "write_private_environment_file as _write_private_environment_file" in runtime_source
    )
    assert "_write_private_environment_file(" in runtime_source
    assert "def write_private_environment_file(" not in runtime_source
    assert "load_authenticated_session" not in environment_source
    assert "ensure_bucket_write_token" not in environment_source


def test_provisioning_runtime_is_direct_without_cli_exports() -> None:
    """Keep authenticated sink lifecycle out of the dry-run-first command."""

    assert provisioning_runtime.__all__ == ["provision_purpleair_sinks"]
    assert not hasattr(provision, "provision_purpleair_sinks")
    assert not hasattr(provision, "resolve_bucket_id")
    command_source = Path(provision.__file__).read_text(encoding="utf-8")
    runtime_source = Path(provisioning_runtime.__file__).read_text(encoding="utf-8")
    assert "provision_purpleair_sinks as _provision_purpleair_sinks" in command_source
    assert "def provision_purpleair_sinks(" not in command_source
    assert "def resolve_bucket_id(" not in command_source
    for live_dependency in (
        "api_get_json",
        "ensure_bucket_write_token",
        "load_authenticated_session",
    ):
        assert live_dependency not in command_source
    for cli_dependency in ("argparse", "os.environ", "print("):
        assert cli_dependency not in runtime_source


def test_admin_token_provisioning_needs_no_configured_sign_in(monkeypatch, tmp_path) -> None:
    """Use the operator token alone, so the configured session credentials can be absent."""

    config = tmp_path / "influx.yaml"
    config.write_text(
        "influxdb:\n  url: https://influx.example.invalid\n  org: IHV\n  org_id: org-1\n",
        encoding="utf-8",
    )
    contexts: list[InfluxRequestContext] = []
    written: list[dict[str, str]] = []
    monkeypatch.setattr(
        provisioning_runtime,
        "load_request_context",
        lambda _path: pytest.fail("an operator token must not sign in"),
    )
    monkeypatch.setattr(
        provisioning_runtime,
        "load_authenticated_session",
        lambda _path: type("Session", (), {"base_url": "https://tb.example.invalid"})(),
    )
    monkeypatch.setattr(
        provisioning_runtime._reference_device,
        "ensure_device",
        lambda _session, **_kwargs: ({"id": {"id": "device-1"}}, False),
    )
    monkeypatch.setattr(
        provisioning_runtime._reference_device,
        "update_server_attributes",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        provisioning_runtime._reference_device,
        "access_token",
        lambda *_a, **_k: "device-token",
    )

    def resolve_bucket_id(context, *, org_id, bucket_name):
        contexts.append(context)
        return "bucket-1"

    monkeypatch.setattr(provisioning_runtime, "resolve_bucket_id", resolve_bucket_id)
    monkeypatch.setattr(
        provisioning_runtime,
        "ensure_bucket_write_token",
        lambda _context, **_kwargs: ("collector-token", False),
    )
    monkeypatch.setattr(
        provisioning_runtime,
        "_write_private_environment_file",
        lambda _path, values: written.append(values),
    )

    provisioning_runtime.provision_purpleair_sinks(
        thingsboard_config=tmp_path / "tb.yaml",
        influxdb_config=config,
        env_output=tmp_path / "purpleair.env",
        sensor_url="http://purpleair.example.invalid/json",
        bucket_name="ihv",
        purpleair_api_key="purpleair-key",
        influxdb_write_url="https://influx.example.invalid",
        influxdb_admin_token="admin",
    )

    (context,) = contexts
    assert context.headers == {"Authorization": "Token admin"}
    assert context.auth_mode == "operator-token"
    assert written[0]["INFLUXDB_TOKEN"] == "collector-token"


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
        "sensors/purpleair/atmos41/compare.py",
        "sensors/dashboard/purpleair/dashboard_provisioning.py",
        "sensors/purpleair/historical/live_tail.py",
        "sensors/purpleair/provisioning/runtime.py",
        "sensors/purpleair/historical/verify.py",
    ):
        source = Path(consumer_path).read_text(encoding="utf-8")
        assert "thingsboard_reference_device as _reference_device" in source


def test_provision_dry_run_does_not_load_credentials(monkeypatch, capsys) -> None:
    """Keep the default command side-effect free and credential independent."""

    monkeypatch.setattr(
        provisioning_runtime,
        "load_authenticated_session",
        lambda *_: pytest.fail("dry-run must not load ThingsBoard credentials"),
    )
    monkeypatch.setattr(sys, "argv", ["purpleair-provision"])

    assert provision.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["apply"] is False
    assert report["deviceName"] == "PurpleAir IHV"
