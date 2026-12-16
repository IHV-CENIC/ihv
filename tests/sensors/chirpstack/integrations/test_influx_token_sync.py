"""Coverage for guarded ChirpStack InfluxDB integration-token synchronization."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from chirpstack_api.api import application_pb2

from sensors.chirpstack.integrations import (
    application_integration_command as integration_command,
    application_integrations as integration_client,
    sync_influxdb_integration_token as influx_sync,
    sync_postgres_http_integration as http_sync,
)
from sensors.chirpstack import client as chirpstack_client
from sensors.chirpstack.integrations.application_integrations import (
    ApplicationIntegrationInventory,
    ChirpStackIntegrationClient,
)
from sensors.chirpstack.client import ChirpStackSettings


class FakeInfluxIntegrationSynchronizer:
    """Keep cloned integration state for synchronization tests."""

    def __init__(self) -> None:
        self.current = {
            name: application_pb2.InfluxDbIntegration(
                application_id=f"application-{index}",
                endpoint="https://influx.example.test/api/v2/write",
                bucket="ihv",
                organization="Iron Horse Vineyards",
                token="stale",
                version=application_pb2.INFLUXDB_2,
            )
            for index, name in enumerate(("one", "two"), start=1)
        }

    def application_integration_inventory(self) -> list[ApplicationIntegrationInventory]:
        """Return each fake application with its configured integration kind."""

        return [
            ApplicationIntegrationInventory(
                name,
                integration.application_id,
                (application_pb2.INFLUX_DB,),
            )
            for name, integration in self.current.items()
        ]

    def get_influxdb_integration(
        self,
        application_id: str,
    ) -> application_pb2.InfluxDbIntegration:
        """Return a fresh protobuf copy like a live detail read."""

        integration = next(
            value for value in self.current.values() if value.application_id == application_id
        )
        cloned = application_pb2.InfluxDbIntegration()
        cloned.CopyFrom(integration)
        return cloned

    def influxdb_integrations(
        self,
    ) -> list[tuple[str, application_pb2.InfluxDbIntegration]]:
        """Return every fake InfluxDB integration in application order."""

        return [
            (
                application.application_name,
                self.get_influxdb_integration(application.application_id),
            )
            for application in self.application_integration_inventory()
        ]

    def update_influxdb_integration(
        self,
        integration: application_pb2.InfluxDbIntegration,
    ) -> None:
        """Replace only the selected integration."""

        name = next(
            key
            for key, value in self.current.items()
            if value.application_id == integration.application_id
        )
        updated = application_pb2.InfluxDbIntegration()
        updated.CopyFrom(integration)
        self.current[name] = updated


def test_integration_client_owns_inventory_traversal() -> None:
    """Read tenant applications and their integration kinds at the direct owner."""

    settings = ChirpStackSettings("http://chirpstack:8080", "key", "tenant")
    applications = Mock()
    applications.List.return_value = application_pb2.ListApplicationsResponse(
        result=[
            application_pb2.ApplicationListItem(id="application-2", name="Zeta"),
            application_pb2.ApplicationListItem(id="application-1", name="Alpha"),
        ]
    )
    applications.ListIntegrations.side_effect = [
        application_pb2.ListIntegrationsResponse(
            result=[
                application_pb2.IntegrationListItem(kind=application_pb2.INFLUX_DB),
                application_pb2.IntegrationListItem(kind=application_pb2.HTTP),
            ]
        ),
        application_pb2.ListIntegrationsResponse(
            result=[application_pb2.IntegrationListItem(kind=application_pb2.MQTT_GLOBAL)]
        ),
    ]
    client = object.__new__(ChirpStackIntegrationClient)
    client.settings = settings
    client.applications = applications

    inventory = client.application_integration_inventory()

    assert inventory == [
        ApplicationIntegrationInventory(
            application_name="Zeta",
            application_id="application-2",
            integration_kind_numbers=(application_pb2.INFLUX_DB, application_pb2.HTTP),
        ),
        ApplicationIntegrationInventory(
            application_name="Alpha",
            application_id="application-1",
            integration_kind_numbers=(application_pb2.MQTT_GLOBAL,),
        ),
    ]
    assert inventory[0].integration_kind_names == ("HTTP", "INFLUX_DB")
    assert "application_items" not in ChirpStackIntegrationClient.__dict__
    assert "integration_items" not in ChirpStackIntegrationClient.__dict__
    applications.List.assert_called_once_with(
        application_pb2.ListApplicationsRequest(limit=100, tenant_id="tenant"),
        metadata=settings.metadata,
        timeout=20,
    )
    assert [
        call.args[0].application_id for call in applications.ListIntegrations.call_args_list
    ] == ["application-2", "application-1"]
    for call in applications.ListIntegrations.call_args_list:
        assert call.kwargs == {"metadata": settings.metadata, "timeout": 20}
    assert "ListIntegrationsRequest" not in Path(integration_client.__file__).read_text(
        encoding="utf-8"
    )


def test_integration_client_owns_detail_and_mutation_transport() -> None:
    """Build every authenticated integration request at the direct owner boundary."""

    settings = ChirpStackSettings("http://chirpstack:8080", "key", "tenant")
    applications = Mock()
    influx = application_pb2.InfluxDbIntegration(application_id="application-1")
    http = application_pb2.HttpIntegration(application_id="application-2")
    applications.GetInfluxDbIntegration.return_value.integration = influx
    applications.GetHttpIntegration.return_value.integration = http
    client = object.__new__(ChirpStackIntegrationClient)
    client.settings = settings
    client.applications = applications

    assert client.get_influxdb_integration("application-1") is influx
    client.update_influxdb_integration(influx)
    assert client.get_http_integration("application-2") is http
    client.create_http_integration(http)
    client.update_http_integration(http)
    client.delete_http_integration("application-2")

    assert (
        applications.GetInfluxDbIntegration.call_args.args[0].application_id == "application-1"
    )
    assert applications.UpdateInfluxDbIntegration.call_args.args[0].integration == influx
    assert applications.GetHttpIntegration.call_args.args[0].application_id == "application-2"
    assert applications.CreateHttpIntegration.call_args.args[0].integration == http
    assert applications.UpdateHttpIntegration.call_args.args[0].integration == http
    assert (
        applications.DeleteHttpIntegration.call_args.args[0].application_id == "application-2"
    )
    for method_name in (
        "GetInfluxDbIntegration",
        "UpdateInfluxDbIntegration",
        "GetHttpIntegration",
        "CreateHttpIntegration",
        "UpdateHttpIntegration",
        "DeleteHttpIntegration",
    ):
        call = getattr(applications, method_name).call_args
        assert call.kwargs == {"metadata": settings.metadata, "timeout": 20}


def test_integration_commands_use_the_shared_application_transport_owner() -> None:
    """Keep transport and command lifecycle construction out of policy commands."""

    assert not hasattr(influx_sync, "InfluxIntegrationSynchronizer")
    assert not hasattr(http_sync, "HttpIntegrationSynchronizer")
    assert integration_client.__all__ == [
        "ApplicationIntegrationInventory",
        "ChirpStackIntegrationClient",
    ]
    assert integration_command.__all__ == [
        "IntegrationSyncOperation",
        "add_integration_sync_arguments",
        "run_integration_sync_command",
    ]
    assert not hasattr(chirpstack_client, "ApplicationIntegrationInventory")
    assert not hasattr(chirpstack_client, "ChirpStackIntegrationClient")
    for module, parser_builder, failure_label in (
        (
            influx_sync,
            influx_sync._build_influx_sync_parser,
            "InfluxDB integration synchronization",
        ),
        (
            http_sync,
            http_sync._build_http_sync_parser,
            "Postgres HTTP integration synchronization",
        ),
    ):
        assert module.main.func is integration_command.run_integration_sync_command
        assert module.main.args == ()
        assert module.main.keywords["parser_builder"] is parser_builder
        assert callable(module.main.keywords["operation"])
        assert module.main.keywords["failure_label"] == failure_label
        assert set(module.main.keywords) == {
            "parser_builder",
            "operation",
            "failure_label",
        }
        assert not hasattr(module, "run_integration_sync_command")
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "run_integration_sync_command" in source
        assert "def main(" not in source
        assert "main = partial(" in source
        assert "load_settings" not in source
        assert "emit_json_report" not in source
        assert "ListApplicationsRequest" not in source
        assert "ListIntegrationsRequest" not in source
        assert "GetInfluxDbIntegrationRequest" not in source
        assert "UpdateInfluxDbIntegrationRequest" not in source
        assert "GetHttpIntegrationRequest" not in source
        assert "CreateHttpIntegrationRequest" not in source
        assert "UpdateHttpIntegrationRequest" not in source
        assert "DeleteHttpIntegrationRequest" not in source


def test_influx_discovery_filters_shared_inventory_without_reordering() -> None:
    """Retain server order while fetching details only for InfluxDB applications."""

    synchronizer = object.__new__(ChirpStackIntegrationClient)
    synchronizer.settings = ChirpStackSettings("http://chirpstack:8080", "key", "tenant")
    synchronizer.application_integration_inventory = Mock(
        return_value=[
            ApplicationIntegrationInventory(
                "Zeta", "application-2", (application_pb2.INFLUX_DB,)
            ),
            ApplicationIntegrationInventory("Alpha", "application-1", (application_pb2.HTTP,)),
        ]
    )
    integration = application_pb2.InfluxDbIntegration(application_id="application-2")
    synchronizer.get_influxdb_integration = Mock(return_value=integration)

    assert synchronizer.influxdb_integrations() == [("Zeta", integration)]
    synchronizer.get_influxdb_integration.assert_called_once_with("application-2")


def test_http_discovery_sorts_shared_inventory_and_preserves_all_kinds() -> None:
    """Preserve HTTP presentation sorting and all-kind reporting at the shared transport."""

    synchronizer = object.__new__(ChirpStackIntegrationClient)
    synchronizer.settings = ChirpStackSettings("http://chirpstack:8080", "key", "tenant")
    synchronizer.application_integration_inventory = Mock(
        return_value=[
            ApplicationIntegrationInventory(
                "Zeta",
                "application-2",
                (application_pb2.INFLUX_DB, application_pb2.HTTP),
            ),
            ApplicationIntegrationInventory(
                "Alpha", "application-1", (application_pb2.MQTT_GLOBAL,)
            ),
        ]
    )
    integration = application_pb2.HttpIntegration(application_id="application-2")
    synchronizer.get_http_integration = Mock(return_value=integration)

    assert synchronizer.http_integrations() == [
        ("Alpha", "application-1", None, ("MQTT_GLOBAL",)),
        ("Zeta", "application-2", integration, ("HTTP", "INFLUX_DB")),
    ]
    synchronizer.get_http_integration.assert_called_once_with("application-2")


def test_integration_sync_commands_share_runtime_and_json_reporting(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Compose both protocol policies through one authenticated command runtime."""

    client = object()
    loaded_paths: list[Path] = []

    def load_settings(path: Path) -> object:
        loaded_paths.append(path)
        return object()

    monkeypatch.setattr(integration_command, "load_settings", load_settings)
    monkeypatch.setattr(
        integration_command,
        "ChirpStackIntegrationClient",
        lambda _settings: client,
    )
    monkeypatch.setenv("CHIRPSTACK_INFLUXDB_TOKEN", "influx-secret")
    monkeypatch.setenv("SENSOR_INGESTION_TOKEN", "http-secret")
    influx_operation = Mock(return_value={"integration": "influxdb"})
    http_operation = Mock(return_value={"integration": "http"})
    monkeypatch.setattr(influx_sync, "synchronize", influx_operation)
    monkeypatch.setattr(http_sync, "synchronize", http_operation)

    assert influx_sync.main(("--chirpstack-env", "influx.env", "--apply")) == 0
    assert json.loads(capsys.readouterr().out) == {"integration": "influxdb"}
    influx_operation.assert_called_once_with(
        synchronizer=client,
        token="influx-secret",
        apply=True,
    )

    assert (
        http_sync.main(
            (
                "--chirpstack-env",
                "http.env",
                "--endpoint",
                "https://map.example.test/chirpstack-integration",
            )
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == {"integration": "http"}
    http_operation.assert_called_once_with(
        synchronizer=client,
        endpoint="https://map.example.test/chirpstack-integration",
        token="http-secret",
        apply=False,
    )
    assert loaded_paths == [Path("influx.env"), Path("http.env")]


@pytest.mark.parametrize(
    ("command", "token_name", "failure_label"),
    [
        (
            influx_sync,
            "CHIRPSTACK_INFLUXDB_TOKEN",
            "InfluxDB integration synchronization",
        ),
        (
            http_sync,
            "SENSOR_INGESTION_TOKEN",
            "Postgres HTTP integration synchronization",
        ),
    ],
)
def test_integration_sync_commands_preserve_operator_error_labels(
    command: object,
    token_name: str,
    failure_label: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Map missing dedicated secrets to each command's established diagnostic."""

    monkeypatch.delenv(token_name, raising=False)

    assert command.main(()) == 1  # type: ignore[attr-defined]
    assert capsys.readouterr().err == f"{failure_label} failed: {token_name} is required\n"


def test_influx_token_sync_preflights_then_updates_and_verifies(monkeypatch) -> None:
    """Change only validated integrations and verify their refreshed credentials."""
    synchronizer = FakeInfluxIntegrationSynchronizer()
    probes: list[str] = []

    def probe(
        integration: application_pb2.InfluxDbIntegration,
        *,
        token: str,
    ) -> int:
        probes.append(token)
        assert integration.version == application_pb2.INFLUXDB_2
        return 204 if token == "rotated" else 401

    monkeypatch.setattr(influx_sync, "probe_v2_token", probe)

    result = influx_sync.synchronize(
        synchronizer=synchronizer,  # type: ignore[arg-type]
        token="rotated",
        apply=True,
    )

    assert result == {
        "apply": True,
        "application_count": 2,
        "integration_version": "INFLUXDB_2",
        "preflight_http_statuses": [204],
        "updated_applications": 2,
        "post_apply_http_statuses": [204],
    }
    assert {item.token for item in synchronizer.current.values()} == {"rotated"}
    assert probes == ["rotated", "rotated", "rotated", "rotated"]


def test_influx_token_sync_refuses_failed_preflight(monkeypatch) -> None:
    """Make no ChirpStack changes when the proposed token cannot write to InfluxDB."""
    synchronizer = FakeInfluxIntegrationSynchronizer()
    monkeypatch.setattr(influx_sync, "probe_v2_token", lambda *args, **kwargs: 401)

    with pytest.raises(ValueError, match="preflight: 401"):
        influx_sync.synchronize(
            synchronizer=synchronizer,  # type: ignore[arg-type]
            token="wrong",
            apply=True,
        )

    assert {item.token for item in synchronizer.current.values()} == {"stale"}


def test_influx_token_sync_rolls_back_failed_post_apply_verification(
    monkeypatch,
) -> None:
    """Restore every original token if refreshed integrations fail verification."""
    synchronizer = FakeInfluxIntegrationSynchronizer()
    probe_count = 0

    def probe(*_args, **_kwargs) -> int:
        nonlocal probe_count
        probe_count += 1
        return 204 if probe_count <= 2 else 401

    monkeypatch.setattr(influx_sync, "probe_v2_token", probe)

    with pytest.raises(ValueError, match="Post-apply integration verification failed"):
        influx_sync.synchronize(
            synchronizer=synchronizer,  # type: ignore[arg-type]
            token="rotated",
            apply=True,
        )

    assert {item.token for item in synchronizer.current.values()} == {"stale"}


def test_influx_token_creation_attempt_records_no_partial_mutation() -> None:
    """Preserve the failed least-privilege attempt without retaining a token."""
    proof = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/influxdb-token-creation-attempt.json"
        ).read_text(encoding="utf-8")
    )

    assert proof["result"] == "operator-credentials-cannot-create-authorizations"
    assert proof["bucket"] == "ihv"
    assert proof["target_permission"] == {
        "action": "write",
        "resource_type": "buckets",
    }
    assert proof["creation_http_status"] == 401
    assert proof["authorization_created"] is False
    assert proof["application_integrations_updated"] == 0
    assert proof["token_in_report"] is False
