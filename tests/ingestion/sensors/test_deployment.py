"""Validate the sensor-ingestion Kubernetes deployment and ChirpStack integration sync."""

from __future__ import annotations

from typing import Any, cast

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import MANIFEST as NODE_MANIFEST
from k8s.nodes.cluster_node_exclusions import load_manifest
from sensors.chirpstack.integrations import sync_postgres_http_integration as integration_sync
from sensors.chirpstack.integrations.application_integrations import (
    ChirpStackIntegrationClient,
)
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import manifest_resource, pod_spec_of
from tests.support.sensor_ingestion_support import REPO_ROOT

SENSOR_INGESTION_MANIFEST = "ingestion/deploy/sensors/k8s/sensor-ingestion.yaml"


def test_deployment_uses_dedicated_image_secrets_and_ingress() -> None:
    """Deploy with the dedicated image, runtime secrets, and integration ingress path."""

    manifest = (REPO_ROOT / SENSOR_INGESTION_MANIFEST).read_text()
    dockerfile = (REPO_ROOT / "ingestion/sensors/k8s/Dockerfile.sensor-ingestion").read_text()
    build_script = (REPO_ROOT / "k8s/images/build_runtime_image_in_k8s.sh").read_text()
    deploy_script = (REPO_ROOT / "map/scripts/deploy_map_stack.sh").read_text()

    assert "name: map-sensor-ingestion-runtime" in manifest
    assert "name: map-postgis-credentials" in manifest
    assert "path: /chirpstack-integration" in manifest
    deployment = manifest_resource(SENSOR_INGESTION_MANIFEST, "Deployment")
    assert deployment["spec"]["replicas"] == 2
    startup = pod_spec_of(deployment)["initContainers"]
    assert len(startup) == 1
    assert startup[0]["name"] == "check-schema"
    assert startup[0]["command"] == ["python", "-m", "ingestion.sensors.check_schema"]
    images = {item["image"] for item in startup + pod_spec_of(deployment)["containers"]}
    assert len(images) == 1
    assert_pinned(images.pop(), OUR_REGISTRY + "ihv-map-sensor-ingestion")
    assert deployment["spec"]["strategy"] == {
        "type": "RollingUpdate",
        "rollingUpdate": {"maxSurge": 2, "maxUnavailable": 0},
    }
    container = pod_spec_of(deployment)["containers"][0]
    assert container["readinessProbe"]["httpGet"]["path"] == "/readyz"
    assert container["readinessProbe"]["timeoutSeconds"] == 15
    assert container["livenessProbe"]["httpGet"]["path"] == "/livez"
    node_terms = pod_spec_of(deployment)["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"]
    assert {
        "key": "kubernetes.io/hostname",
        "operator": "NotIn",
        "values": load_manifest(NODE_MANIFEST)["profiles"]["core-services"],
    } in node_terms[0]["matchExpressions"]
    assert pod_spec_of(deployment)["affinity"]["podAntiAffinity"] == {
        "requiredDuringSchedulingIgnoredDuringExecution": [
            {
                "labelSelector": {"matchLabels": {"app": "map-sensor-ingestion"}},
                "topologyKey": "kubernetes.io/hostname",
            }
        ]
    }
    disruption_budget = manifest_resource(SENSOR_INGESTION_MANIFEST, "PodDisruptionBudget")
    assert disruption_budget["spec"] == {
        "maxUnavailable": 1,
        "selector": {"matchLabels": {"app": "map-sensor-ingestion"}},
    }
    assert "${FIELD_CAPTURE_COMPONENT:=api}" in build_script
    from k8s.images.native_image_catalog import load_native_image_catalog

    sensor = next(
        entry
        for entry in load_native_image_catalog()
        if entry.family == "runtime" and entry.component == "sensor"
    )
    assert sensor.dockerfile == "ingestion/sensors/k8s/Dockerfile.sensor-ingestion"
    assert sensor.export_name == "MAP_SENSOR_INGESTION_IMAGE"
    assert "k8s_image_component_spec" in build_script
    assert sensor.sources_file is not None
    sensor_sources = (REPO_ROOT / sensor.sources_file).read_text(encoding="utf-8").splitlines()
    for dependency in (
        "sensors/transport/http_transport.py",
        "sensors/influxdb/query_transport.py",
        "sensors/influxdb/sensor_notebook.py",
        "sensors/influxdb/sensor_notebook_sources.py",
        "common/postgres/runtime.py",
        "common/config/environment.py",
        "common/io/json_helpers.py",
        "common/values/numeric_values.py",
        "common/values/time_helpers.py",
    ):
        assert dependency in dockerfile
        assert dependency in sensor_sources
    assert "sensor_ingestion_manifest=ingestion/deploy/sensors/k8s/sensor-ingestion.yaml" in (
        deploy_script
    )


class _FakeSynchronizer:
    """Record created and updated integrations, and read back what it created."""

    def __init__(self) -> None:
        self.created: list[Any] = []
        self.updated: list[Any] = []

    def http_integrations(self) -> list[tuple[str, str, Any, tuple[str, ...]]]:
        if self.created:
            return [
                (
                    "application",
                    "7d1f11d6-b8ec-4d5b-b3f4-29661390405f",
                    self.created[0],
                    ("HTTP", "INFLUX_DB", "MQTT_GLOBAL", "THINGS_BOARD"),
                )
            ]
        return [
            (
                "application",
                "7d1f11d6-b8ec-4d5b-b3f4-29661390405f",
                None,
                ("INFLUX_DB", "MQTT_GLOBAL", "THINGS_BOARD"),
            )
        ]

    def create_http_integration(self, integration: object) -> None:
        self.created.append(integration)

    def update_http_integration(self, integration: object) -> None:
        self.updated.append(integration)

    def delete_http_integration(self, application_id: str) -> None:
        raise AssertionError(application_id)


def test_http_integration_sync_creates_and_rereads(monkeypatch: pytest.MonkeyPatch) -> None:
    """Create the HTTP integration, then read it back to verify the write."""

    synchronizer = _FakeSynchronizer()
    monkeypatch.setattr(integration_sync, "_preflight", lambda endpoint, token: 204)

    report = integration_sync.synchronize(
        synchronizer=cast(ChirpStackIntegrationClient, synchronizer),
        endpoint="https://map.example/chirpstack-integration",
        token="secret",
        apply=True,
    )

    assert report["created"] == 1
    assert report["verified"] == 1
    assert report["integration_kinds_after"]["application"] == [
        "HTTP",
        "INFLUX_DB",
        "MQTT_GLOBAL",
        "THINGS_BOARD",
    ]
    assert report["token_in_report"] is False
    assert "secret" not in str(report)


def test_migration_job_finishes_before_application_rollout() -> None:
    """Run bounded DDL separately and gate deployment on the matching image's Job."""

    job = yaml.safe_load(
        (REPO_ROOT / "ingestion/deploy/sensors/k8s/sensor-schema-migration.yaml").read_text()
    )
    assert job["metadata"]["generateName"] == "map-sensor-schema-"
    assert job["spec"]["backoffLimit"] == 0
    assert job["spec"]["activeDeadlineSeconds"] == 660
    pod = pod_spec_of(job)
    assert not pod["automountServiceAccountToken"]
    assert pod["restartPolicy"] == "Never"
    assert "volumes" not in pod
    api = pod_spec_of(manifest_resource(SENSOR_INGESTION_MANIFEST, "Deployment"))[
        "containers"
    ][0]
    assert pod["containers"][0]["image"] == api["image"]
    assert pod["containers"][0]["command"] == ["python", "-m", "ingestion.sensors.migrate"]
    identity = next(
        item
        for item in pod["containers"][0]["env"]
        if item["name"] == "SENSOR_INGESTION_MIGRATION_POD_UID"
    )
    assert identity["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.uid"
    deploy = (REPO_ROOT / "map/scripts/deploy_map_stack.sh").read_text()
    wait = deploy.index("-m k8s.migrations.sensor_migration_deploy")
    apply = deploy.index('apply -f "$repo_root/$sensor_ingestion_manifest"')
    assert wait < apply
    assert "MAP_SENSOR_MIGRATION_JOURNAL:?" in deploy
