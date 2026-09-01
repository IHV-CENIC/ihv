"""Resource-policy coverage for the live InfluxDB primary and standby."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
TARGET_DIGEST = "b8d940ca9376f85118260f5b6bd236b8a00b1749c3350c5578d4cde8e27f31f2"
TARGET_IMAGE = f"influxdb:2.7.12@sha256:{TARGET_DIGEST}"


def _container(relative_path: str) -> dict[str, Any]:
    """Load the single InfluxDB container from one strategic merge patch."""

    patch = yaml.safe_load((REPO_ROOT / relative_path).read_text())
    return patch["spec"]["template"]["spec"]["containers"][0]


def test_influxdb_resource_patches_keep_stateful_headroom() -> None:
    """Keep bounded query headroom while reserving measured steady-state capacity."""

    primary = _container("dashboard/influxdb/influxdb-primary-resource-patch.yaml")
    standby = _container("dashboard/influxdb/influxdb-standby-resource-patch.yaml")

    assert primary == {
        "name": "influxdb2",
        "image": TARGET_IMAGE,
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
                "cpu": "500m",
                "memory": "2Gi",
                "ephemeral-storage": "0",
            },
            "limits": {"cpu": "600m", "memory": "2400Mi", "ephemeral-storage": "10Gi"},
        },
    }
    assert standby == {
        "name": "influxdb2",
        "image": TARGET_IMAGE,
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
            "requests": {"cpu": "600m", "memory": "2400Mi"},
            "limits": {"cpu": "600m", "memory": "2400Mi"},
        },
    }

    assert standby["resources"]["requests"] == standby["resources"]["limits"]


def test_timescaledb_bridge_uses_the_standby_first_read_proxy() -> None:
    """Keep bridge reads off the primary while reverse writes still reach it."""

    bridge = _container("dashboard/influxdb/influxdb-timescaledb-bridge-patch.yaml")

    assert bridge == {
        "name": "bridge",
        "env": [
            {
                "name": "INFLUXDB_URL",
                "value": "http://influxdb-proxy:80",
            }
        ],
    }


def test_metadata_snapshot_is_colocated_with_the_watchdog_backup_mounts() -> None:
    """Avoid cross-node RWO reattachment races between the two scheduled readers."""

    patch = yaml.safe_load(
        (
            REPO_ROOT / "dashboard" / "influxdb" / "influxdb-metadata-snapshot-patch.yaml"
        ).read_text()
    )
    pod_spec = patch["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    assert pod_spec["nodeSelector"] == {"kubernetes.io/hostname": "nrp-c16.nysernet.org"}


def test_watchdog_runs_after_metadata_snapshot_finalization() -> None:
    """Avoid treating the newest in-progress metadata snapshot as corrupt."""

    patch = yaml.safe_load(
        (REPO_ROOT / "dashboard" / "influxdb" / "influxdb-watchdog-patch.yaml").read_text()
    )

    assert patch["spec"]["schedule"] == "7,37 * * * *"


def test_standby_reconcile_retries_in_fresh_pods() -> None:
    """Recover from one transient API or node-local pod failure."""

    patch = yaml.safe_load(
        (
            REPO_ROOT
            / "dashboard"
            / "influxdb"
            / "influxdb-standby-reconcile-patch.yaml"
        ).read_text()
    )
    job_spec = patch["spec"]["jobTemplate"]["spec"]

    assert job_spec["backoffLimit"] == 3
    assert job_spec["template"]["spec"]["restartPolicy"] == "Never"


def test_influxdb_resource_reconciler_updates_one_database_at_a_time() -> None:
    """Keep the standby healthy before restarting the primary writer."""

    script = (
        REPO_ROOT / "dashboard" / "influxdb" / "reconcile_influxdb_resources.sh"
    ).read_text()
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
    assert 'TARGET_VERSION="InfluxDB v2.7.12"' in script
    assert 'influxd version | grep -F "${TARGET_VERSION}"' in script
