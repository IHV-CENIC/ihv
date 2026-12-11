"""Resource-policy coverage for the live InfluxDB primary and standby."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from tests.support.k8s_manifest_support import pod_spec_of


REPO_ROOT = Path(__file__).resolve().parents[2]


def _container(relative_path: str) -> dict[str, Any]:
    """Load the single InfluxDB container from one strategic merge patch."""

    patch = yaml.safe_load((REPO_ROOT / relative_path).read_text())
    return pod_spec_of(patch)["containers"][0]


def test_influxdb_resource_patches_keep_stateful_headroom() -> None:
    """Keep bounded query headroom while reserving the default CPU request floor."""

    primary = _container("sensors/influxdb/influxdb-primary-resource-patch.yaml")
    standby = _container("sensors/influxdb/influxdb-standby-resource-patch.yaml")

    assert primary == {
        "name": "influxdb2",
        "env": [
            {
                "name": "INFLUXD_STORAGE_MAX_CONCURRENT_COMPACTIONS",
                "value": "1",
            },
            {"name": "INFLUXD_QUERY_CONCURRENCY", "value": "4"},
            {"name": "INFLUXD_QUERY_QUEUE_SIZE", "value": "64"},
            {"name": "INFLUXD_QUERY_INITIAL_MEMORY_BYTES", "value": "16777216"},
            {"name": "INFLUXD_QUERY_MEMORY_BYTES", "value": "536870912"},
            {"name": "INFLUXD_QUERY_MAX_MEMORY_BYTES", "value": "1073741824"},
        ],
        "resources": {
            "requests": {
                "cpu": "1",
                "memory": "2Gi",
                "ephemeral-storage": "0",
            },
            "limits": {"cpu": "1", "memory": "2400Mi", "ephemeral-storage": "10Gi"},
        },
    }
    assert standby == {
        "name": "influxdb2",
        "env": [
            {
                "name": "INFLUXD_STORAGE_MAX_CONCURRENT_COMPACTIONS",
                "value": "1",
            },
            {"name": "INFLUXD_QUERY_CONCURRENCY", "value": "4"},
            {"name": "INFLUXD_QUERY_QUEUE_SIZE", "value": "64"},
            {"name": "INFLUXD_QUERY_INITIAL_MEMORY_BYTES", "value": "16777216"},
            {"name": "INFLUXD_QUERY_MEMORY_BYTES", "value": "268435456"},
            {"name": "INFLUXD_QUERY_MAX_MEMORY_BYTES", "value": "536870912"},
        ],
        "resources": {
            "requests": {"cpu": "1", "memory": "2Gi"},
            "limits": {"cpu": "1", "memory": "2Gi"},
        },
    }

    assert standby["resources"]["requests"] == standby["resources"]["limits"]


def test_timescaledb_bridge_uses_the_standby_first_read_proxy() -> None:
    """Keep bridge reads off the primary while reverse writes still reach it."""

    bridge = _container("sensors/influxdb/influxdb-timescaledb-bridge-patch.yaml")

    assert bridge == {
        "name": "bridge",
        "env": [
            {
                "name": "INFLUXDB_URL",
                "value": "http://influxdb-proxy:80",
            }
        ],
    }


def test_west_metadata_snapshot_patch_removes_old_central_node_pin() -> None:
    """Keep resource reconciliation from restoring a Central mount dependency."""

    patch = yaml.safe_load(
        (REPO_ROOT / "sensors/influxdb/influxdb-metadata-snapshot-patch.yaml").read_text()
    )
    pod_spec = pod_spec_of(patch)
    assert pod_spec["nodeSelector"] == {
        "kubernetes.io/hostname": None,
        "topology.kubernetes.io/region": "us-west",
    }


def test_watchdog_runs_after_metadata_snapshot_finalization() -> None:
    """Avoid treating the newest in-progress metadata snapshot as corrupt."""

    patch = yaml.safe_load(
        (REPO_ROOT / "sensors/influxdb/influxdb-watchdog-patch.yaml").read_text()
    )

    assert patch["spec"]["schedule"] == "7,37 * * * *"


def test_standby_reconcile_retries_in_fresh_pods() -> None:
    """Recover from one transient API or node-local pod failure."""

    patch = yaml.safe_load(
        (REPO_ROOT / "sensors/influxdb/influxdb-standby-reconcile-patch.yaml").read_text()
    )
    job_spec = patch["spec"]["jobTemplate"]["spec"]

    assert job_spec["backoffLimit"] == 3
    assert job_spec["template"]["spec"]["restartPolicy"] == "Never"


def test_influxdb_resource_reconciler_updates_one_database_at_a_time() -> None:
    """Keep the standby healthy before restarting the primary writer."""

    script = (REPO_ROOT / "sensors/influxdb/reconcile_influxdb_resources.sh").read_text()
    expected_order = [
        "reconcile_statefulset \\\n  influxdb-standby",
        "reconcile_statefulset \\\n  nrp-thingsboard-influxdb-influxdb2",
    ]

    assert script.index(expected_order[0]) < script.index(expected_order[1])
    assert "influx ping --host http://127.0.0.1:8086" in script
    assert 'rollout status "statefulset/${name}"' in script
    assert "deployment/influxdb-timescaledb-bridge" in script
    assert "influxdb-timescaledb-bridge-patch.yaml" in script
    assert "cronjob/influxdb-metadata-snapshot" in script
    assert "influxdb-metadata-snapshot-patch.yaml" in script
    assert "cronjob/influxdb-standby-reconcile" in script
    assert "influxdb-standby-reconcile-patch.yaml" in script
    assert "cronjob/influxdb-watchdog" in script
    assert "influxdb-watchdog-patch.yaml" in script
    assert "TARGET_VERSION" not in script
    assert "influxd version" in script
