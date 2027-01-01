"""Verify regional PostgreSQL storage, credentials, write policy, and alert behavior."""

from copy import deepcopy
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import load_manifest
from tests.support.k8s_manifest_support import manifest_documents, manifest_resource

ROOT = Path(__file__).parents[3]
REGIONAL = ROOT / "sensors/thingsboard/k8s/regional"


def test_regional_replicas_use_independent_storage_and_preserve_identity():
    """Replicas copy the database without becoming writers or requiring new credentials."""
    primary = yaml.safe_load(
        (ROOT / "sensors/thingsboard/k8s/native/00-postgres.yaml").read_text()
    )["spec"]
    replicas = manifest_documents(REGIONAL / "postgres-replicas.yaml")
    assert len(replicas) == 3
    assert primary["affinity"]["nodeSelector"] == {"topology.kubernetes.io/region": "us-west"}
    assert primary["postgresql"]["synchronous"] == {
        "method": "any",
        "number": 1,
        "dataDurability": "preferred",
    }
    assert primary["postgresql"]["parameters"]["max_slot_wal_keep_size"] == "4GB"
    for replica, region, zone in zip(
        replicas, ["east", "south-east", "pacific"], ["mghpcc", "gatech", None], strict=True
    ):
        spec = replica["spec"]
        assert replica["metadata"]["name"] == "thingsboard-postgres-" + region
        # South-East and Pacific keep their claims as data mirrors with no running Pod.
        assert replica["metadata"].get("annotations", {}) == (
            {} if region == "east" else {"cnpg.io/hibernation": "on"}
        )
        # A hibernated mirror has no Pod, so a PDB that wants one available Pod always alerts.
        assert spec["enablePDB"] is (region == "east")
        assert spec["instances"] == 1
        assert spec["replica"] == {
            "primary": "thingsboard-native-postgres",
            "source": "thingsboard-native-postgres",
        }
        assert spec["bootstrap"]["pg_basebackup"] == {
            "source": "thingsboard-native-postgres",
            "database": "thingsboard",
            "owner": "thingsboard",
            "secret": {"name": "thingsboard-native-postgres-app"},
        }
        assert spec["imageName"] == primary["imageName"]
        assert spec["resources"] == {
            "requests": {
                "cpu": "1000m",
                "memory": "12Gi",
                "ephemeral-storage": "1Gi",
            },
            "limits": {
                "cpu": "1000m",
                "memory": "12Gi",
                "ephemeral-storage": "4Gi",
            },
        }
        # Each copy takes the primary's parameters, except the WAL kept for the mirrors, which
        # needs the 20 GiB WAL volume of the primary.
        assert spec["postgresql"]["parameters"] == {
            **primary["postgresql"]["parameters"],
            "wal_keep_size": "4GB",
        }
        assert "synchronous" not in spec["postgresql"]
        assert "minSyncReplicas" not in spec and "maxSyncReplicas" not in spec
        for field, size in [("storage", "40Gi"), ("walStorage", "10Gi")]:
            assert spec[field] == {"storageClass": "rook-ceph-block-" + region, "size": size}
        if region in ("east", "pacific"):
            # Any node of the site outside the registry profile, and no host of its own.
            node_affinity = spec["affinity"]["nodeAffinity"]
            required = node_affinity["requiredDuringSchedulingIgnoredDuringExecution"]
            assert required["nodeSelectorTerms"] == [
                {
                    "matchExpressions": [
                        {
                            "key": "kubernetes.io/hostname",
                            "operator": "NotIn",
                            "values": load_manifest()["profiles"]["monitoring"],
                        }
                    ]
                }
            ]
        if region == "pacific":
            # Hawaii, near the Pacific Ceph pool. The region pacific also holds Korea,
            # Singapore, and Guam.
            expected_selector = {
                "topology.kubernetes.io/region": "pacific",
                "topology.kubernetes.io/zone": "hawaii",
                "kubernetes.io/arch": "amd64",
            }
            assert "preferredDuringSchedulingIgnoredDuringExecution" not in node_affinity
            assert "tolerations" not in spec["affinity"]
        elif region == "east":
            # Any us-east node outside the registry profile, with MGHPCC preferred.
            expected_selector = {
                "topology.kubernetes.io/region": "us-east",
                "kubernetes.io/arch": "amd64",
            }
            [preferred] = node_affinity["preferredDuringSchedulingIgnoredDuringExecution"]
            assert preferred["preference"]["matchExpressions"][0]["values"] == [zone]
        else:
            expected_selector = {
                "topology.kubernetes.io/region": "us-east",
                "topology.kubernetes.io/zone": zone,
            }
        assert spec["affinity"]["nodeSelector"] == expected_selector
        # A woken mirror is Ready only when it streams again. The refresh job waits for that.
        assert spec.get("probes") == (
            None
            if region == "east"
            else {"readiness": {"type": "streaming", "maximumLag": "16Mi"}}
        )
        source = spec["externalClusters"][0]
        # Each copy streams from the primary. CloudNativePG keeps no barman archive to read.
        assert "barmanObjectStore" not in source
        assert source["connectionParameters"]["sslmode"] == "verify-full"
        assert source["connectionParameters"]["user"] == "streaming_replica"
        assert source["connectionParameters"]["options"] == "-c wal_sender_timeout=60s"
        assert "wal_sender_timeout" not in primary["postgresql"]["parameters"]
        assert (
            source["connectionParameters"]["host"]
            == "thingsboard-native-postgres-rw.nrp-thingsboard.svc"
        )
        for field, secret, key in [
            ("sslKey", "replication", "tls.key"),
            ("sslCert", "replication", "tls.crt"),
            ("sslRootCert", "ca", "ca.crt"),
        ]:
            assert source[field] == {
                "name": "thingsboard-native-postgres-" + secret,
                "key": key,
            }


def test_west_recovery_copy_reserves_its_measured_memory():
    """The extra West copy peaked at 3.8 GiB of total memory, so 8 GiB keeps double room."""
    copy = manifest_resource(
        manifest_documents(REGIONAL / "postgres-west-recovery.yaml"),
        "Cluster",
        "thingsboard-postgres-west-recovery",
    )
    assert copy["spec"]["resources"] == {
        "limits": {"cpu": "1000m", "ephemeral-storage": "4Gi", "memory": "8Gi"},
        "requests": {"cpu": "1000m", "ephemeral-storage": "1Gi", "memory": "8Gi"},
    }
    # The copy keeps streaming on its original claims.
    assert copy["spec"]["storage"] == {"storageClass": "rook-ceph-block", "size": "40Gi"}
    assert copy["spec"]["walStorage"] == {"storageClass": "rook-ceph-block", "size": "10Gi"}
    assert copy["spec"]["postgresql"]["parameters"]["shared_buffers"] == "1536MB"


def test_metrics_services_follow_each_cluster_including_primary_changes():
    """Metrics select all cluster instances rather than one hard-coded primary Pod."""
    documents = manifest_documents(REGIONAL / "postgres-monitoring.yaml")
    services = [doc for doc in documents if doc["kind"] == "Service"]
    monitor = manifest_resource(documents, "ServiceMonitor")
    assert len(services) == 4
    for service in services:
        cluster = service["metadata"]["name"].removesuffix("-metrics")
        assert service["spec"]["selector"] == {"cnpg.io/cluster": cluster}
        assert service["metadata"]["labels"] == monitor["spec"]["selector"]["matchLabels"]
        assert service["spec"]["ports"] == [
            {"name": "metrics", "port": 9187, "targetPort": 9187}
        ]
    assert monitor["spec"]["endpoints"][0]["port"] == "metrics"
    assert monitor["metadata"]["labels"]["prometheus"] == "k8s"


@pytest.mark.parametrize("region", ["east"])
def test_regional_alerts_cover_outage_lag_capacity_and_recovery(tmp_path, region):
    """Replay actual exporter label shapes, including WAL size versus volume capacity."""
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for PostgreSQL alert replay"
    document = yaml.safe_load((REGIONAL / "postgres-alerts.yaml").read_text())
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump({"groups": document["spec"]["groups"]}))
    namespace = 'namespace="nrp-thingsboard"'
    labels = (
        namespace
        + f',pod="thingsboard-postgres-{region}-1"'
        + f',service="thingsboard-postgres-{region}-metrics"'
    )
    healthy = [
        {
            "series": f'up{{{namespace},service="thingsboard-postgres-{region}-metrics"}}',
            "values": "1+0x24",
        }
        for region in ["east"]
    ]
    alert_count = 'count(ALERTS{alertname="%s",alertstate="firing"}) or vector(0)'
    cases = []
    for name, series, alert, expected in [
        (
            "lag",
            [
                (f"cnpg_pg_replication_lag{{{labels}}}", "301+0x24"),
                (f"cnpg_pg_replication_in_recovery{{{labels}}}", "1+0x24"),
            ],
            "IHVPostgresReplicaLagHigh",
            1,
        ),
        (
            "receiver stopped",
            [
                (f"cnpg_pg_replication_is_wal_receiver_up{{{labels}}}", "0+0x24"),
                (f"cnpg_pg_replication_in_recovery{{{labels}}}", "1+0x24"),
            ],
            "IHVPostgresWalReceiverStopped",
            1,
        ),
        (
            "primary has no receiver",
            [
                (f"cnpg_pg_replication_is_wal_receiver_up{{{labels}}}", "0+0x24"),
                (f"cnpg_pg_replication_in_recovery{{{labels}}}", "0+0x24"),
            ],
            "IHVPostgresWalReceiverStopped",
            0,
        ),
        (
            "WAL grew past 70 percent of its volume",
            [
                (f'cnpg_collector_pg_wal{{{labels},value="volume_size"}}', "10737418240+0x24"),
                (f'cnpg_collector_pg_wal{{{labels},value="size"}}', "8589934592+0x24"),
            ],
            "IHVPostgresWalStorageHigh",
            1,
        ),
        (
            # The primary keeps 8GB of WAL on 20 GiB for the hibernated mirrors.
            "kept WAL on the primary volume",
            [
                (f'cnpg_collector_pg_wal{{{labels},value="volume_size"}}', "21474836480+0x24"),
                (f'cnpg_collector_pg_wal{{{labels},value="size"}}', "8707375104+0x24"),
            ],
            "IHVPostgresWalStorageHigh",
            0,
        ),
        (
            "capacity is not use",
            [
                (f'cnpg_collector_pg_wal{{{labels},value="volume_size"}}', "10737418240+0x24"),
                (f'cnpg_collector_pg_wal{{{labels},value="size"}}', "2147483648+0x24"),
            ],
            "IHVPostgresWalStorageHigh",
            0,
        ),
        (
            "lag recovered",
            [
                (f"cnpg_pg_replication_lag{{{labels}}}", "301+0x16 0+0x8"),
                (f"cnpg_pg_replication_in_recovery{{{labels}}}", "1+0x24"),
            ],
            "IHVPostgresReplicaLagHigh",
            0,
        ),
        (
            "space low",
            [
                (
                    f'kubelet_volume_stats_available_bytes{{{namespace},persistentvolumeclaim="thingsboard-postgres-east-1-wal"}}',
                    "10+0x24",
                ),
                (
                    f'kubelet_volume_stats_capacity_bytes{{{namespace},persistentvolumeclaim="thingsboard-postgres-east-1-wal"}}',
                    "100+0x24",
                ),
            ],
            "IHVPostgresVolumeSpaceLow",
            1,
        ),
    ]:
        cases.append(
            {
                "name": name,
                "interval": "30s",
                "input_series": healthy
                + [{"series": metric, "values": values} for metric, values in series],
                "promql_expr_test": [
                    {
                        "expr": alert_count % alert,
                        "eval_time": "10m",
                        "exp_samples": [{"labels": "{}", "value": expected}],
                    }
                ],
            }
        )
    for name, inputs, expected in [
        # The hibernated South-East and Pacific copies have no target, and they raise no alert.
        ("the streaming copy is healthy", healthy, 0),
        ("the streaming copy is missing", [], 1),
        ("the streaming copy is down", [{**healthy[0], "values": "0+0x24"}], 1),
    ]:
        cases.append(
            {
                "name": name,
                "interval": "30s",
                "input_series": inputs,
                "promql_expr_test": [
                    {
                        "expr": alert_count % "IHVPostgresRegionalReplicaUnavailable",
                        "eval_time": "10m",
                        "exp_samples": [{"labels": "{}", "value": expected}],
                    }
                ],
            }
        )
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {"rule_files": [str(rules)], "evaluation_interval": "30s", "tests": cases}
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_generated_replicas_match_maintained_artifact():
    """Require regeneration when shared primary settings or regional placement changes."""
    from sensors.thingsboard.regional_postgres import REGIONS, replica_manifest

    primary = yaml.safe_load(
        (ROOT / "sensors/thingsboard/k8s/native/00-postgres.yaml").read_text()
    )
    replicas = manifest_documents(REGIONAL / "postgres-replicas.yaml")
    assert replicas == [replica_manifest(primary, region) for region in REGIONS]
    with pytest.raises(ValueError, match="Unsupported"):
        replica_manifest(primary, "us-west")


@pytest.mark.parametrize("region", ["east", "south-east", "pacific"])
def test_replica_connection_uses_source_namespace(region):
    """Connect each replica to its source namespace without changing the source input."""
    from sensors.thingsboard.regional_postgres import replica_manifest

    primary = yaml.safe_load(
        (ROOT / "sensors/thingsboard/k8s/native/00-postgres.yaml").read_text()
    )
    primary["metadata"]["namespace"] = "tenant-sensors"
    primary["spec"]["resources"]["requests"]["memory"] = "24Gi"
    primary["spec"]["resources"]["limits"]["memory"] = "24Gi"
    original = deepcopy(primary)
    replica = replica_manifest(primary, region)
    assert replica["metadata"]["namespace"] == "tenant-sensors"
    connection = replica["spec"]["externalClusters"][0]["connectionParameters"]
    assert connection["host"] == "thingsboard-native-postgres-rw.tenant-sensors.svc"
    assert replica["spec"]["resources"]["requests"]["memory"] == "12Gi"
    assert replica["spec"]["resources"]["limits"]["memory"] == "12Gi"
    assert primary == original
