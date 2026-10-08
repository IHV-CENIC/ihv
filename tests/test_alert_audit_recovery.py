"""Protect an independent audit receiver without changing notification ownership."""

from pathlib import Path
import shutil
import subprocess
from typing import Any

import pytest
import yaml

from k8s.cluster_node_exclusions import MANIFEST, load_manifest


ROOT = Path(__file__).parents[1]
DIRECTORY = ROOT / "k8s/monitoring"


def _documents(name: str) -> list[dict[str, Any]]:
    """Read the maintained independent-audit resources."""
    return list(yaml.safe_load_all((DIRECTORY / name).read_text()))


def test_audit_database_has_fresh_claims_and_no_map_replication() -> None:
    """Keep the new audit writer separate from Map data and ownership."""
    certificate, cluster = _documents("alert-audit-postgres.yaml")
    assert certificate["kind"] == "Certificate"
    spec = cluster["spec"]
    assert spec["instances"] == 1
    assert spec["bootstrap"] == {
        "initdb": {
            "database": "ihv_alert_audit",
            "owner": "ihv_alert_audit",
            "dataChecksums": True,
        }
    }
    assert "superuserSecret" not in spec
    assert spec["replica"] == {
        "primary": "ihv-alert-audit-postgres",
        "source": "ihv-alert-audit-postgres-east",
    }
    assert {entry["name"] for entry in spec["externalClusters"]} == {
        "ihv-alert-audit-postgres",
        "ihv-alert-audit-postgres-east",
    }
    assert spec["enableSuperuserAccess"] is False
    assert spec["storage"] == {"storageClass": "rook-ceph-block", "size": "10Gi"}
    assert spec["walStorage"] == {"storageClass": "rook-ceph-block", "size": "5Gi"}
    assert spec["affinity"]["nodeSelector"]["topology.kubernetes.io/region"] == "us-west"
    assert spec["certificates"]["serverTLSSecret"] == "ihv-alert-audit-postgres-server"
    assert spec["resources"]["requests"] == {"cpu": "1", "memory": "4Gi"}
    assert spec["postgresql"]["parameters"]["wal_keep_size"] == "1GB"
    assert spec["postgresql"]["parameters"]["max_slot_wal_keep_size"] == "2GB"


def test_audit_mirror_is_read_only_and_uses_independent_regional_storage() -> None:
    """Require a native East copy without making West commits wait for it."""
    certificate, cluster = _documents("alert-audit-postgres-east.yaml")
    spec = cluster["spec"]
    source = "ihv-alert-audit-postgres"
    assert spec["replica"] == {"primary": source, "source": source}
    assert spec["bootstrap"]["pg_basebackup"]["source"] == source
    assert spec["storage"] == {"storageClass": "rook-ceph-block-east", "size": "10Gi"}
    assert spec["walStorage"] == {"storageClass": "rook-ceph-block-east", "size": "5Gi"}
    assert spec["affinity"]["nodeSelector"]["topology.kubernetes.io/region"] == "us-east"
    assert spec["certificates"]["serverTLSSecret"] == certificate["spec"]["secretName"]
    external = spec["externalClusters"]
    assert {entry["name"] for entry in external} == {source, source + "-east"}
    assert external[0]["connectionParameters"]["sslmode"] == "verify-full"
    assert external[0]["sslRootCert"] == {"name": "map-postgis-native-ca", "key": "tls.crt"}
    primary = _documents("alert-audit-postgres.yaml")[1]["spec"]
    assert "synchronous" not in primary["postgresql"]
    assert "synchronous_standby_names" not in primary["postgresql"]["parameters"]


@pytest.mark.parametrize(
    "manifest", ["alert-audit-postgres.yaml", "alert-audit-postgres-east.yaml"]
)
def test_distributed_audit_handoff_preserves_replication_and_role_identity(
    manifest: str,
) -> None:
    """A return path needs both names and the same verified replication identity."""
    cluster = _documents(manifest)[1]
    spec = cluster["spec"]
    primary = "ihv-alert-audit-postgres"
    assert spec["replica"]["primary"] == primary
    assert spec["replica"]["source"] != cluster["metadata"]["name"]
    assert "promotionToken" not in spec["replica"]
    assert "cnpg.io/fencedInstances" not in cluster["metadata"].get("annotations", {})
    for external in spec["externalClusters"]:
        connection = external["connectionParameters"]
        assert connection["host"] == external["name"] + "-rw.ihv-cenic.svc"
        assert connection["application_name"] == cluster["metadata"]["name"]
        assert connection["user"] == "streaming_replica"
        assert connection["sslmode"] == "verify-full"
        assert connection["connect_timeout"] == "5"
        assert external["sslKey"] == {"name": primary + "-replication", "key": "tls.key"}
        assert external["sslCert"] == {"name": primary + "-replication", "key": "tls.crt"}
        assert external["sslRootCert"] == {"name": "map-postgis-native-ca", "key": "tls.crt"}
    if cluster["metadata"]["name"] != primary:
        assert spec["bootstrap"]["pg_basebackup"]["secret"]["name"] == primary + "-app"
        assert spec["certificates"]["clientCASecret"] == primary + "-ca"
        assert spec["certificates"]["replicationTLSSecret"] == primary + "-replication"


def test_audit_receiver_is_internal_and_uses_only_its_database_identity() -> None:
    """Require scoped credentials, verified TLS, and database-backed readiness."""
    documents = _documents("alert-audit-api.yaml")
    assert {document["kind"] for document in documents} == {
        "Deployment",
        "Service",
        "PodDisruptionBudget",
    }
    deployment = documents[0]
    assert deployment["metadata"]["name"] == "ihv-alert-audit"
    assert deployment["spec"]["replicas"] == 2
    pod = deployment["spec"]["template"]["spec"]
    assert pod["automountServiceAccountToken"] is False
    assert not {"map-postgis-credentials", "ihv-prometheus-email-smtp"} & {
        item["valueFrom"]["secretKeyRef"]["name"]
        for container in pod["containers"] + pod["initContainers"]
        for item in container["env"]
        if "secretKeyRef" in item.get("valueFrom", {})
    }
    for container in pod["containers"] + pod["initContainers"]:
        environment = {entry["name"]: entry for entry in container["env"]}
        assert environment["SENSOR_INGESTION_POSTGRES_HOST"]["value"] == (
            "ihv-alert-audit-postgres-rw.ihv-cenic.svc"
        )
        assert environment["PGSSLMODE"]["value"] == "verify-full"
        assert environment["PGSSLROOTCERT"]["value"] == "/postgres-ca/tls.crt"
        assert environment["SENSOR_INGESTION_POSTGRES_PASSWORD"]["valueFrom"][
            "secretKeyRef"
        ] == {"name": "ihv-alert-audit-postgres-app", "key": "password"}
        assert "envFrom" not in container
        assert container["resources"]["requests"] == {"cpu": "1", "memory": "2Gi"}
        assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert pod["volumes"] == [
        {
            "name": "postgres-ca",
            "secret": {
                "secretName": "map-postgis-native-ca",
                "items": [{"key": "tls.crt", "path": "tls.crt"}],
            },
        }
    ]
    service = next(item for item in documents if item["kind"] == "Service")
    assert service["spec"]["type"] == "ClusterIP"
    assert service["spec"]["selector"] == {"app": "ihv-alert-audit"}
    assert pod["containers"][0]["readinessProbe"]["httpGet"]["path"] == "/readyz"
    assert pod["initContainers"][0]["command"] == [
        "python",
        "-m",
        "ingestion.sensors.check_schema",
    ]


def test_migration_and_runtime_share_image_and_independent_database() -> None:
    """Bootstrap the same independent schema the unchanged receiver checks."""
    job = _documents("alert-audit-schema.yaml")[0]
    runtime = _documents("alert-audit-api.yaml")[0]["spec"]["template"]["spec"]
    pod = job["spec"]["template"]["spec"]
    container = pod["containers"][0]
    assert container["image"] == runtime["containers"][0]["image"]
    assert "@sha256:" in container["image"]
    assert container["command"] == ["python", "-m", "ingestion.sensors.migrate"]
    assert job["spec"]["backoffLimit"] == 0
    assert job["spec"]["activeDeadlineSeconds"] == 660
    assert pod["automountServiceAccountToken"] is False
    assert [
        item
        for item in container["env"]
        if item["name"] != "SENSOR_INGESTION_MIGRATION_POD_UID"
    ] == runtime["containers"][0]["env"]


def test_new_placements_are_registered_and_follow_owned_profiles() -> None:
    """Keep API and migration exclusions under the existing registry owner."""
    registry = load_manifest(MANIFEST)
    for name in ("alert-audit-api.yaml", "alert-audit-schema.yaml"):
        assert "k8s/monitoring/" + name in registry["targets"]
    api = _documents("alert-audit-api.yaml")[0]["spec"]["template"]["spec"]
    schema = _documents("alert-audit-schema.yaml")[0]["spec"]["template"]["spec"]
    assert schema["affinity"]["nodeAffinity"] == api["affinity"]["nodeAffinity"]
    for pod in (api, schema):
        exclusions = pod["affinity"]["nodeAffinity"][
            "requiredDuringSchedulingIgnoredDuringExecution"
        ]["nodeSelectorTerms"][0]["matchExpressions"][0]
        assert exclusions["values"] == registry["profiles"]["csub-storage"]


@pytest.mark.parametrize(
    ("alert_name", "metric", "region", "values", "eval_time", "fires"),
    [
        ("TargetUnavailable", "up", "west", "1+0x10", "7m", False),
        ("TargetUnavailable", "up", "east", "0+0x10", "1m", False),
        ("TargetUnavailable", "up", "east", "0+0x10", "3m", True),
        ("TargetUnavailable", "up", "west", "0+0x10", "3m", True),
        ("TargetUnavailable", "up", "east", None, "3m", True),
        ("TargetUnavailable", "up", "west", None, "3m", True),
        ("TargetUnavailable", "up", "west", "0+0x2 1+0x7", "7m", False),
        ("MirrorDisconnected", "receiver", "east", "1+0x10", "7m", False),
        ("MirrorDisconnected", "receiver", "east", "0+0x10", "1m", False),
        ("MirrorDisconnected", "receiver", "east", "0+0x10", "3m", True),
        ("MirrorDisconnected", "receiver", "east", None, "3m", True),
        ("MirrorDisconnected", "receiver", "east", "0+0x2 1+0x7", "7m", False),
        ("ReplicaLag", "lag", "east", "0+0x10", "7m", False),
        ("ReplicaLag", "lag", "east", "60+0x10", "7m", False),
        ("ReplicaLag", "lag", "east", "61+0x10", "4m", False),
        ("ReplicaLag", "lag", "east", "61+0x10", "6m", True),
        ("ReplicaLag", "lag", "east", None, "6m", True),
        ("ReplicaLag", "lag", "east", "61+0x3 0+0x6", "7m", False),
        ("WALSpaceUnverified", "available", "west", "30+0x10", "7m", False),
        ("WALSpaceUnverified", "available", "west", "29+0x10", "4m", False),
        ("WALSpaceUnverified", "available", "west", "29+0x10", "6m", True),
        ("WALSpaceUnverified", "available", "east", "29+0x10", "6m", True),
        ("WALSpaceUnverified", "available", "west", None, "6m", True),
        ("WALSpaceUnverified", "available", "east", None, "6m", True),
        ("WALSpaceUnverified", "capacity", "west", None, "6m", True),
        ("WALSpaceUnverified", "capacity", "east", None, "6m", True),
        ("WALSpaceUnverified", "available", "west", "29+0x3 90+0x6", "7m", False),
    ],
)
def test_audit_reliability_with_real_prometheus(
    tmp_path: Path,
    alert_name: str,
    metric: str,
    region: str,
    values: str | None,
    eval_time: str,
    fires: bool,
) -> None:
    """Replay missing metrics, outages, thresholds, short spikes, and recovery."""
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for audit alert verification"
    rule_document = _documents("alert-audit-monitoring.yaml")[-1]
    rule = next(
        item
        for item in rule_document["spec"]["groups"][0]["rules"]
        if item["alert"] == "IHVAlertAudit" + alert_name
    )
    series: dict[tuple[str, str], tuple[str, str]] = {}
    for location in ("west", "east"):
        database = "ihv-alert-audit-postgres" + ("-east" if location == "east" else "")
        labels = (
            f'namespace="ihv-cenic",ihv_audit_region="{location}",service="{database}-metrics"'
        )
        series["up", location] = (f"up{{{labels}}}", "1+0x10")
        claim_labels = f'namespace="ihv-cenic",persistentvolumeclaim="{database}-1-wal"'
        for field, default in (("available", "90+0x10"), ("capacity", "100+0x10")):
            series[field, location] = (
                f"kubelet_volume_stats_{field}_bytes{{{claim_labels}}}",
                default,
            )
        if location == "east":
            series["receiver", location] = (
                f"cnpg_pg_replication_is_wal_receiver_up{{{labels}}}",
                "1+0x10",
            )
            series["lag", location] = (
                f"cnpg_pg_replication_lag{{{labels}}}",
                "0+0x10",
            )
    changed_series, _ = series[metric, region]
    if values is None:
        del series[metric, region]
    else:
        series[metric, region] = (changed_series, values)
    inputs = [{"series": name, "values": samples} for name, samples in series.values()]
    # A healthy unrelated namespace must neither mask a missing owned series nor alert.
    inputs.append(
        {
            "series": changed_series.replace('namespace="ihv-cenic"', 'namespace="other"'),
            "values": "1+0x10",
        }
    )
    dynamic_labels = {"namespace": "ihv-cenic"}
    if alert_name == "WALSpaceUnverified":
        database = "ihv-alert-audit-postgres" + ("-east" if region == "east" else "")
        dynamic_labels["persistentvolumeclaim"] = database + "-1-wal"
    else:
        dynamic_labels["ihv_audit_region"] = region
    annotations = rule["annotations"].copy()
    for label, value in dynamic_labels.items():
        annotations = {
            name: text.replace("{{ $labels." + label + " }}", value)
            for name, text in annotations.items()
        }
    expected = (
        [{"exp_labels": {**rule["labels"], **dynamic_labels}, "exp_annotations": annotations}]
        if fires
        else []
    )
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump({"groups": [{"name": "audit", "rules": [rule]}]}))
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(rules)],
                "evaluation_interval": "1m",
                "tests": [
                    {
                        "interval": "1m",
                        "input_series": inputs,
                        "alert_rule_test": [
                            {
                                "eval_time": eval_time,
                                "alertname": rule["alert"],
                                "exp_alerts": expected,
                            }
                        ],
                    }
                ],
            }
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + result.stderr
