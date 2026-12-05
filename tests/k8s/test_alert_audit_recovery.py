"""Protect an independent audit receiver without changing notification ownership."""

from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import MANIFEST, load_manifest


ROOT = Path(__file__).parents[2]
DIRECTORY = ROOT / "k8s/monitoring"


def _documents(name: str) -> list[dict[str, Any]]:
    """Read the maintained independent-audit resources."""
    return list(yaml.safe_load_all((DIRECTORY / name).read_text()))


def test_both_audit_databases_expose_the_replay_metric() -> None:
    """Qualify replay metrics before and after a regional switchover."""
    resources = _documents("alert-audit-monitoring.yaml")
    config = next(item for item in resources if item["kind"] == "ConfigMap")
    monitor = next(item for item in resources if item["kind"] == "ServiceMonitor")
    query = yaml.safe_load(config["data"]["queries"])["ihv_audit_replay_backlog"]
    assert query["primary"] is True
    metrics_regex = monitor["spec"]["endpoints"][0]["metricRelabelings"][0]["regex"]
    assert re.fullmatch(metrics_regex, "cnpg_ihv_audit_replay_backlog_bytes")

    for filename in ("alert-audit-postgres.yaml", "alert-audit-postgres-east.yaml"):
        cluster = next(item for item in _documents(filename) if item["kind"] == "Cluster")
        assert cluster["spec"]["monitoring"]["customQueriesConfigMap"] == [
            {"name": config["metadata"]["name"], "key": "queries"}
        ]


def test_connection_owner_has_only_verified_writer_transport_settings() -> None:
    """Keep one mutable writer host without copying credentials into public settings."""
    config = _documents("alert-audit-connection.yaml")[0]
    assert config["metadata"]["name"] == "ihv-alert-audit-connection"
    assert config["data"] == {
        "host": "ihv-alert-audit-postgres-rw.ihv-cenic.svc",
        "port": "5432",
        "sslmode": "verify-full",
        "sslrootcert": "/postgres-ca/tls.crt",
    }
    assert not config.get("immutable", False)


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
    assert spec["resources"] == {
        "requests": {"cpu": "1", "memory": "2Gi"},
        "limits": {"cpu": "1", "memory": "2400Mi"},
    }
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
    budget = {"cpu": "500m", "memory": "512Mi"}
    for container in pod["containers"] + pod["initContainers"]:
        environment = {entry["name"]: entry for entry in container["env"]}
        for variable, key in {
            "SENSOR_INGESTION_POSTGRES_HOST": "host",
            "SENSOR_INGESTION_POSTGRES_PORT": "port",
            "PGSSLMODE": "sslmode",
            "PGSSLROOTCERT": "sslrootcert",
        }.items():
            assert environment[variable]["valueFrom"] == {
                "configMapKeyRef": {"name": "ihv-alert-audit-connection", "key": key}
            }
            assert "value" not in environment[variable]
        assert environment["SENSOR_INGESTION_POSTGRES_PASSWORD"]["valueFrom"][
            "secretKeyRef"
        ] == {"name": "ihv-alert-audit-postgres-app", "key": "password"}
        assert "envFrom" not in container
        assert container["resources"] == {"requests": budget, "limits": budget}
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
        ("MirrorDisconnected", "receiver", "west", "1+0x10", "7m", False),
        ("MirrorDisconnected", "receiver", "west", "0+0x10", "1m", False),
        ("MirrorDisconnected", "receiver", "west", "0+0x10", "3m", True),
        ("MirrorDisconnected", "receiver", "west", None, "3m", True),
        ("MirrorDisconnected", "receiver", "west", "0+0x2 1+0x7", "7m", False),
        ("ReplicaLag", "lag", "east", "0+0x10", "7m", False),
        ("ReplicaLag", "lag", "east", "60+0x10", "7m", False),
        ("ReplicaLag", "lag", "east", "61+0x10", "4m", False),
        ("ReplicaLag", "lag", "east", "61+0x10", "6m", True),
        ("ReplicaLag", "lag", "east", None, "6m", True),
        ("ReplicaLag", "lag", "east", "61+0x3 0+0x6", "7m", False),
        ("ReplicaLag", "lag", "west", "0+0x10", "7m", False),
        ("ReplicaLag", "lag", "west", "60+0x10", "7m", False),
        ("ReplicaLag", "lag", "west", "61+0x10", "4m", False),
        ("ReplicaLag", "lag", "west", "61+0x10", "6m", True),
        ("ReplicaLag", "lag", "west", None, "6m", True),
        ("ReplicaLag", "lag", "west", "61+0x3 0+0x6", "7m", False),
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
        if item.get("alert") == "IHVAlertAudit" + alert_name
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
        mirror = region if metric in {"receiver", "lag"} else "east"
        series["role", location] = (
            f"cnpg_pg_replication_in_recovery{{{labels}}}",
            "1+0x10" if location == mirror else "0+0x10",
        )
        series["receiver", location] = (
            f"cnpg_pg_replication_is_wal_receiver_up{{{labels}}}",
            "1+0x10" if location == mirror else "0+0x10",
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
    _replay_rule(tmp_path, rule, inputs, expected, eval_time)


def _replay_rule(
    tmp_path: Path,
    rule: dict[str, Any],
    inputs: list[dict[str, str]],
    expected: list[dict[str, Any]],
    eval_time: str,
    *,
    recording_rules: tuple[dict[str, Any], ...] = (),
) -> None:
    """Run the maintained alert with explicit samples and expected Prometheus results."""
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for audit alert verification"
    rules = tmp_path / "rules.yaml"
    rules.write_text(
        yaml.safe_dump({"groups": [{"name": "audit", "rules": [*recording_rules, rule]}]})
    )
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


@pytest.mark.parametrize(
    ("primary_region", "overrides", "fires"),
    [
        pytest.param("west", {}, False, id="caught-up-east"),
        pytest.param("east", {}, False, id="caught-up-west-after-promotion"),
        pytest.param("west", {"backlog": "48+0x10"}, True, id="sustained-backlog"),
        pytest.param("west", {"backlog": None}, True, id="missing-primary-backlog"),
        pytest.param("west", {"backlog": "0 _ _ _ _ _ _ _"}, True, id="old-primary-backlog"),
        pytest.param("west", {"backlog": "-1+0x10"}, True, id="invalid-primary-backlog"),
        pytest.param("west", {"primary_up": "0+0x10"}, True, id="failed-primary-scrape"),
        pytest.param("west", {"primary_role": "1+0x10"}, True, id="source-is-another-mirror"),
        pytest.param("west", {"primary_role": None}, True, id="missing-primary-role"),
        pytest.param("west", {"mirror_receiver": "0+0x10"}, True, id="receiver-down"),
        pytest.param("west", {"mirror_up": "0+0x10"}, True, id="failed-mirror-scrape"),
        pytest.param("west", {"lag": None}, True, id="missing-mirror-lag"),
        pytest.param("west", {"other_client": "0+0x10"}, True, id="ambiguous-primary-client"),
        pytest.param(
            "west",
            {"backlog": None, "wrong_application": "0+0x10"},
            True,
            id="unrelated-client",
        ),
        pytest.param(
            "west",
            {"primary_role": "0 _ 0 _ 0 _ 0 _", "backlog": "_ 0 _ 0 _ 0 _ 0"},
            True,
            id="primary-sample-time-does-not-match-role",
        ),
        pytest.param(
            "west",
            {"primary_up": "1 _ 1 _ 1 _ 1 _", "backlog": "_ 0 _ 0 _ 0 _ 0"},
            True,
            id="primary-sample-time-does-not-match-scrape",
        ),
        pytest.param(
            "west",
            {"mirror_receiver": "1 _ 1 _ 1 _ 1 _", "lag": "_ 720 _ 720 _ 720 _ 720"},
            True,
            id="mirror-sample-time-does-not-match-receiver",
        ),
        pytest.param(
            "west",
            {"backlog": None, "old_backlog": "0+0x10"},
            True,
            id="coalesced-zero-without-replay-position",
        ),
        pytest.param(
            "west",
            {"backlog": None, "wrong_address": "0+0x10"},
            True,
            id="primary-connection-to-different-address",
        ),
        pytest.param(
            "west",
            {
                "mirror_receiver": "0+0x10",
                "sibling_up": "1+0x10",
                "sibling_lag": "0+0x10",
                "sibling_role": "1+0x10",
                "sibling_receiver": "1+0x10",
            },
            True,
            id="same-region-sibling-cannot-vouch-for-lag-source",
        ),
        pytest.param(
            "west",
            {"lag": None, "sibling_lag": "0+0x10", "sibling_role": "1+0x10"},
            True,
            id="same-region-sibling-cannot-hide-missing-mirror-lag",
        ),
        pytest.param(
            "east",
            {"lag": "0 0 stale _ _ _ _ _", "sibling_lag": "0+0x10", "sibling_role": "1+0x10"},
            True,
            id="same-region-sibling-cannot-hide-stale-mirror-lag",
        ),
        pytest.param(
            "west",
            {"lag": None, "sibling_role": "1+0x10"},
            True,
            id="two-missing-scrapes-still-use-one-regional-alert",
        ),
    ],
)
def test_replica_lag_uses_current_primary_backlog(
    tmp_path: Path,
    primary_region: str,
    overrides: dict[str, str | None],
    fires: bool,
) -> None:
    """Separate the replayed transaction age from WAL still awaiting replay."""
    mirror = "east" if primary_region == "west" else "west"
    database_names = {
        "west": "ihv-alert-audit-postgres",
        "east": "ihv-alert-audit-postgres-east",
    }
    primary_database = database_names[primary_region]
    mirror_database = database_names[mirror]
    primary_labels = (
        f'namespace="ihv-cenic",service="{primary_database}-metrics",ihv_audit_region="{primary_region}",'
        'pod="primary",instance="primary:9187",job="primary",endpoint="metrics"'
    )
    mirror_address, mirror_instance = (
        ("10.0.0.2", "10.0.0.2:9187") if mirror == "east" else ("fd00::2", "[fd00::2]:9187")
    )
    mirror_target_labels = (
        f'namespace="ihv-cenic",service="{mirror_database}-metrics",ihv_audit_region="{mirror}",'
        'job="mirror",endpoint="metrics"'
    )
    mirror_labels = f'{mirror_target_labels},pod="mirror",instance="{mirror_instance}"'
    sibling_labels = f'{mirror_target_labels},pod="sibling",instance="10.0.0.3:9187"'
    client_labels = f'{primary_labels},application_name="{mirror_database}"'
    backlog_metric = "cnpg_ihv_audit_replay_backlog_bytes"
    series: dict[str, tuple[str, str | None]] = {
        "lag": (f"cnpg_pg_replication_lag{{{mirror_labels}}}", "720+0x10"),
        "backlog": (
            f'{backlog_metric}{{{client_labels},client_addr="{mirror_address}",client_port="1234"}}',
            "0+0x10",
        ),
        "other_client": (
            f'{backlog_metric}{{{client_labels},client_addr="{mirror_address}",client_port="5678"}}',
            None,
        ),
        "old_backlog": (
            f"cnpg_pg_stat_replication_replay_diff_bytes{{{client_labels}}}",
            None,
        ),
        "wrong_address": (f'{backlog_metric}{{{client_labels},client_addr="10.0.0.3"}}', None),
        "wrong_application": (
            f'{backlog_metric}{{{primary_labels},application_name="other"}}',
            None,
        ),
        "primary_lag": (f"cnpg_pg_replication_lag{{{primary_labels}}}", "0+0x10"),
        "primary_role": (f"cnpg_pg_replication_in_recovery{{{primary_labels}}}", "0+0x10"),
        "primary_up": (f"up{{{primary_labels}}}", "1+0x10"),
        "mirror_role": (f"cnpg_pg_replication_in_recovery{{{mirror_labels}}}", "1+0x10"),
        "mirror_receiver": (
            f"cnpg_pg_replication_is_wal_receiver_up{{{mirror_labels}}}",
            "1+0x10",
        ),
        "mirror_up": (f"up{{{mirror_labels}}}", "1+0x10"),
        "sibling_up": (f"up{{{sibling_labels}}}", None),
        "sibling_lag": (f"cnpg_pg_replication_lag{{{sibling_labels}}}", None),
        "sibling_role": (f"cnpg_pg_replication_in_recovery{{{sibling_labels}}}", None),
        "sibling_receiver": (
            f"cnpg_pg_replication_is_wal_receiver_up{{{sibling_labels}}}",
            None,
        ),
    }
    inputs = []
    for name, (labels, default) in series.items():
        values = overrides.get(name, default)
        if values is not None:
            inputs.append({"series": labels, "values": values})
    rules = _documents("alert-audit-monitoring.yaml")[-1]["spec"]["groups"][0]["rules"]
    rule = next(item for item in rules if item.get("alert") == "IHVAlertAuditReplicaLag")
    expected = []
    if fires:
        expected.append(
            {
                "exp_labels": {
                    **rule["labels"],
                    "namespace": "ihv-cenic",
                    "ihv_audit_region": mirror,
                },
                "exp_annotations": {
                    key: value.replace("{{ $labels.ihv_audit_region }}", mirror)
                    for key, value in rule["annotations"].items()
                },
            }
        )
    recordings = tuple(item for item in rules if "record" in item)
    _replay_rule(tmp_path, rule, inputs, expected, "7m", recording_rules=recordings)


@pytest.mark.parametrize(
    "west_role,east_role,eval_time,expected_regions",
    [
        ("0+0x10", "1+0x10", "7m", []),
        ("1+0x10", "0+0x10", "7m", []),
        (None, "1+0x10", "1m", []),
        (None, "1+0x10", "3m", ["west"]),
        ("0+0x10", None, "3m", ["east"]),
        ("0+0x10", "0+0x10", "3m", ["west", "east"]),
        ("1+0x10", "1+0x10", "3m", ["west", "east"]),
        ("0+0x10", "2+0x10", "3m", ["west", "east"]),
        ("0+0x10", "0+0x2 1+0x7", "7m", []),
    ],
)
def test_mirror_alert_rejects_unknown_roles_without_requiring_writer_receivers(
    tmp_path: Path,
    west_role: str | None,
    east_role: str | None,
    eval_time: str,
    expected_regions: list[str],
) -> None:
    """Require known exclusive roles while allowing a healthy writer with no WAL receiver."""
    rule = next(
        x
        for x in _documents("alert-audit-monitoring.yaml")[-1]["spec"]["groups"][0]["rules"]
        if x.get("alert") == "IHVAlertAuditMirrorDisconnected"
    )
    inputs = []
    for region, role in (("west", west_role), ("east", east_role)):
        database = "ihv-alert-audit-postgres" + ("-east" if region == "east" else "")
        labels = (
            f'namespace="ihv-cenic",ihv_audit_region="{region}",service="{database}-metrics"'
        )
        if role is not None:
            inputs.append(
                {"series": f"cnpg_pg_replication_in_recovery{{{labels}}}", "values": role}
            )
            if role.startswith("1+"):
                inputs.append(
                    {
                        "series": f"cnpg_pg_replication_is_wal_receiver_up{{{labels}}}",
                        "values": "1+0x10",
                    }
                )
    # The recovery case needs a receiver once its East role becomes a mirror.
    if east_role == "0+0x2 1+0x7":
        inputs.append(
            {
                "series": (
                    'cnpg_pg_replication_is_wal_receiver_up{namespace="ihv-cenic",'
                    'ihv_audit_region="east",service="ihv-alert-audit-postgres-east-metrics"}'
                ),
                "values": "0+0x2 1+0x7",
            }
        )
    inputs.append(
        {
            "series": (
                'cnpg_pg_replication_in_recovery{namespace="other",ihv_audit_region="west",'
                'service="ihv-alert-audit-postgres-metrics"}'
            ),
            "values": "0+0x10",
        }
    )
    expected = []
    for region in expected_regions:
        annotations = {
            k: v.replace("{{ $labels.ihv_audit_region }}", region)
            for k, v in rule["annotations"].items()
        }
        expected.append(
            {
                "exp_labels": {
                    **rule["labels"],
                    "namespace": "ihv-cenic",
                    "ihv_audit_region": region,
                },
                "exp_annotations": annotations,
            }
        )
    _replay_rule(tmp_path, rule, inputs, expected, eval_time)


@pytest.mark.parametrize(
    ("failed", "failed_at", "archived_at", "eval_time", "fires"),
    [
        pytest.param("0+0x30", "0+0x30", "300+0x30", "28m", False, id="archiving"),
        # A three-minute S3 outage that recovers must not page ten minutes later.
        pytest.param(
            "0+0x5 1 2 3+0x22",
            "0+0x5 360 420 480+0x22",
            "300+0x8 540+0x21",
            "16m",
            False,
            id="burst-then-recovery",
        ),
        pytest.param(
            "0+0x5 1+1x25",
            "0+0x5 360+60x25",
            "300+0x30",
            "28m",
            True,
            id="failing-for-ten-minutes",
        ),
    ],
)
def test_wal_archive_failures_alert_before_the_wal_volume_fills(
    tmp_path: Path, failed: str, failed_at: str, archived_at: str, eval_time: str, fires: bool
) -> None:
    """A failed archiver keeps WAL on the volume, which fills in about 20 hours."""
    resources = _documents("alert-audit-monitoring.yaml")
    monitor = next(item for item in resources if item["kind"] == "ServiceMonitor")
    metrics_regex = monitor["spec"]["endpoints"][0]["metricRelabelings"][0]["regex"]
    for name in (
        "cnpg_pg_stat_archiver_last_failed_time",
        "cnpg_pg_stat_archiver_last_archived_time",
        "cnpg_pg_stat_archiver_seconds_since_last_archival",
        "cnpg_collector_pg_wal_archive_status",
    ):
        assert re.fullmatch(metrics_regex, name), name
    rule = next(
        item
        for item in resources[-1]["spec"]["groups"][0]["rules"]
        if item.get("alert") == "IHVAlertAuditWALArchiveFailing"
    )
    assert rule["labels"]["severity"] == "critical"
    labels = (
        '{namespace="ihv-cenic",ihv_audit_region="west",'
        'service="ihv-alert-audit-postgres-metrics",pod="ihv-alert-audit-postgres-1"}'
    )
    other = labels.replace('namespace="ihv-cenic"', 'namespace="other"')
    inputs = [
        {"series": "cnpg_pg_stat_archiver_failed_count" + labels, "values": failed},
        {"series": "cnpg_pg_stat_archiver_last_failed_time" + labels, "values": failed_at},
        {"series": "cnpg_pg_stat_archiver_last_archived_time" + labels, "values": archived_at},
        # Another namespace must not alert.
        {"series": "cnpg_pg_stat_archiver_last_failed_time" + other, "values": "360+60x30"},
        {"series": "cnpg_pg_stat_archiver_last_archived_time" + other, "values": "300+0x30"},
    ]
    annotations = {
        name: text.replace("{{ $labels.ihv_audit_region }}", "west")
        for name, text in rule["annotations"].items()
    }
    expected = (
        [
            {
                "exp_labels": {
                    **rule["labels"],
                    "namespace": "ihv-cenic",
                    "ihv_audit_region": "west",
                },
                "exp_annotations": annotations,
            }
        ]
        if fires
        else []
    )
    _replay_rule(tmp_path, rule, inputs, expected, eval_time)
