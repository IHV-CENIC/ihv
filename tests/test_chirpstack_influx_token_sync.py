"""Coverage for guarded ChirpStack InfluxDB integration-token synchronization."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from chirpstack_api.api import application_pb2

from dashboard.chirpstack import (
    sync_influxdb_integration_token as influx_sync,
    sync_postgres_http_integration as http_sync,
)
from dashboard.chirpstack.client import (
    ApplicationIntegrationInventory,
    ChirpStackApplicationClient,
    ChirpStackSettings,
)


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


def test_integration_commands_use_the_shared_application_transport_owner() -> None:
    """Keep gRPC request construction and synchronizer subclasses out of policy commands."""

    assert not hasattr(influx_sync, "InfluxIntegrationSynchronizer")
    assert not hasattr(http_sync, "HttpIntegrationSynchronizer")
    for module in (influx_sync, http_sync):
        source = Path(module.__file__).read_text(encoding="utf-8")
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

    synchronizer = object.__new__(ChirpStackApplicationClient)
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

    synchronizer = object.__new__(ChirpStackApplicationClient)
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


def test_influx_token_requires_a_dedicated_secret() -> None:
    """Do not silently reuse the independent operator authentication surface."""
    with pytest.raises(ValueError, match="CHIRPSTACK_INFLUXDB_TOKEN is required"):
        influx_sync._required_token("CHIRPSTACK_INFLUXDB_TOKEN", {})
    assert (
        influx_sync._required_token(
            "CHIRPSTACK_INFLUXDB_TOKEN",
            {"CHIRPSTACK_INFLUXDB_TOKEN": "rotated"},
        )
        == "rotated"
    )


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
            "dashboard/chirpstack/reconciliation/influxdb-token-creation-attempt.json"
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
