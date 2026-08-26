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

    def integrations(self) -> list[tuple[str, application_pb2.InfluxDbIntegration]]:
        """Return fresh protobuf copies like a live read."""
        result = []
        for name, integration in self.current.items():
            cloned = application_pb2.InfluxDbIntegration()
            cloned.CopyFrom(integration)
            result.append((name, cloned))
        return result

    def update_token(
        self,
        integration: application_pb2.InfluxDbIntegration,
        token: str,
    ) -> None:
        """Replace only the selected integration's token."""
        name = next(
            key
            for key, value in self.current.items()
            if value.application_id == integration.application_id
        )
        updated = application_pb2.InfluxDbIntegration()
        updated.CopyFrom(integration)
        updated.token = token
        self.current[name] = updated


def test_integration_synchronizers_share_the_application_client_owner() -> None:
    """Keep transport setup and inventory traversal out of policy owners."""

    for synchronizer in (
        influx_sync.InfluxIntegrationSynchronizer,
        http_sync.HttpIntegrationSynchronizer,
    ):
        assert issubclass(synchronizer, ChirpStackApplicationClient)
        assert "__init__" not in synchronizer.__dict__
        assert "application_integration_inventory" not in synchronizer.__dict__

    for module in (influx_sync, http_sync):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "ListApplicationsRequest" not in source
        assert "ListIntegrationsRequest" not in source


def test_influx_discovery_filters_shared_inventory_without_reordering() -> None:
    """Retain server order while fetching details only for InfluxDB applications."""

    synchronizer = object.__new__(influx_sync.InfluxIntegrationSynchronizer)
    synchronizer.settings = ChirpStackSettings("http://chirpstack:8080", "key", "tenant")
    synchronizer.applications = Mock()
    synchronizer.application_integration_inventory = Mock(
        return_value=[
            ApplicationIntegrationInventory(
                "Zeta", "application-2", (application_pb2.INFLUX_DB,)
            ),
            ApplicationIntegrationInventory("Alpha", "application-1", (application_pb2.HTTP,)),
        ]
    )
    integration = application_pb2.InfluxDbIntegration(application_id="application-2")
    synchronizer.applications.GetInfluxDbIntegration.return_value.integration = integration

    assert synchronizer.integrations() == [("Zeta", integration)]
    request = synchronizer.applications.GetInfluxDbIntegration.call_args.args[0]
    assert request.application_id == "application-2"


def test_http_discovery_sorts_shared_inventory_and_preserves_all_kinds() -> None:
    """Keep HTTP presentation sorting and kind reporting outside the shared transport."""

    synchronizer = object.__new__(http_sync.HttpIntegrationSynchronizer)
    synchronizer.settings = ChirpStackSettings("http://chirpstack:8080", "key", "tenant")
    synchronizer.applications = Mock()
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
    synchronizer.applications.GetHttpIntegration.return_value.integration = integration

    assert synchronizer.application_integrations() == [
        ("Alpha", "application-1", None, ("MQTT_GLOBAL",)),
        ("Zeta", "application-2", integration, ("HTTP", "INFLUX_DB")),
    ]
    request = synchronizer.applications.GetHttpIntegration.call_args.args[0]
    assert request.application_id == "application-2"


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
