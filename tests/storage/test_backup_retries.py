"""Backups that are safe to run again retry a failed or stalled Pod within their deadline.

A failed Pod used to end the daily run, and the backup then waited up to 24 hours for the next
schedule. Each retry count follows what another attempt can change:

- The Dagster and regional S3 copies skip what already matches and delete nothing. The waits
  between retries start at 10 seconds and double, about 10 minutes in all for 6 retries. They
  also wait out a lock that a lost Pod still holds.
- The Qdrant snapshot prunes older snapshots after its receipt. A failure after the prune can
  push out one older snapshot, so it retries twice.
- The CVAT backend backup prunes older copies after it verifies the new one. A failure after
  the prune adds one more archive pair for that day, so it retries once.
- The coordinated CVAT backup deletes nothing. Its deadline holds three full attempts.
- The direct-ODM state snapshot is content-addressed, so a retry of the same state adds no
  archive. It retries once.
- The ThingsBoard dump and the InfluxDB backups write one more copy on a retry and prune the
  same old copies, so they retry twice.
- A failed or stalled WAL-G ``backup-push`` leaves no complete backup, so it retries twice.

A Pod that never starts, after a stalled pull or on a failed node, used to hold its Job until
the Job deadline. On December 30 that cost the ThingsBoard dump its daily run. So the backups
with a slot split the Job deadline into one equal slot for each try, and their Pod deadline
ends 60 s before the end of a slot. Each slot is at least 20 minutes, and at least three times
the slowest run of the 30 days before December 30. A long WAL-G backup with one run on record
keeps its former Pod deadline as its slot.

Node remediation evicts the Pod from a failed node. That Pod is not a failure. The InfluxDB
backups restart a failed container in its Pod, and a Pod failure policy needs ``Never``, so
an evicted InfluxDB Pod counts as a try.
"""

from pathlib import Path
from typing import Any, NamedTuple

import pytest

from tests.support.k8s_manifest_support import manifest_documents

ROOT = Path(__file__).resolve().parents[2]
EVICTION_IGNORED = {
    "rules": [
        {
            "action": "Ignore",
            "onPodConditions": [{"type": "DisruptionTarget", "status": "True"}],
        }
    ]
}


class Retries(NamedTuple):
    """The manifest of a backup CronJob, its retry count, its Job deadline, and its slot.

    ``slot`` is the seconds of each try, or None when one try may use the whole deadline.
    ``evictions`` is False when the Job counts an evicted Pod as a try.
    """

    manifest: str
    backoff_limit: int
    deadline: int
    slot: int | None = None
    evictions: bool = True


RETRIES = {
    "map-dagster-artifacts-east": Retries("storage/k8s/dagster-artifacts-east.yaml", 6, 64800),
    "regional-s3-artifacts-central": Retries(
        "storage/k8s/regional-s3-artifacts.yaml", 6, 43200
    ),
    "regional-s3-artifacts-east": Retries("storage/k8s/regional-s3-artifacts.yaml", 6, 43200),
    "qdrant-snapshot-east": Retries("storage/k8s/qdrant-snapshot-east.yaml", 2, 1800),
    "cvat-backend-backup-west": Retries("storage/k8s/cvat-backend-backup.yaml", 1, 2400, 1200),
    "cvat-backend-backup-central": Retries(
        "storage/k8s/cvat-backend-backup.yaml", 1, 2400, 1200
    ),
    "cvat-backend-backup-east": Retries("storage/k8s/cvat-backend-backup.yaml", 1, 2400, 1200),
    "cvat-coordinated-backup-east": Retries(
        "storage/k8s/cvat-coordinated-backup.yaml", 2, 10800, 3600
    ),
    "direct-odm-state-backup-s3": Retries(
        "storage/recovery/protection/odm-state-backup.yaml", 1, 3000, 1500
    ),
    "direct-odm-state-backup-east": Retries(
        "storage/recovery/protection/odm-state-backup.yaml", 1, 3000, 1500
    ),
    "thingsboard-native-postgres-backup": Retries(
        "sensors/thingsboard/k8s/native/07-backup.yaml", 2, 10800, 3600
    ),
    "influxdb-backup": Retries("sensors/influxdb/full-backup.yaml", 2, 18000, 6000, False),
    "influxdb-backup-central": Retries(
        "sensors/influxdb/full-backup.yaml", 2, 18000, 6000, False
    ),
    "influxdb-backup-south-east": Retries(
        "sensors/influxdb/full-backup.yaml", 2, 18000, 6000, False
    ),
    "cvat-postgres-walg-backup": Retries(
        "vision/cvat/k8s/cvat-postgres-walg.yaml", 2, 3600, 1200
    ),
    "ihv-alert-audit-postgres-walg-backup": Retries(
        "k8s/monitoring/alert-audit-postgres-walg.yaml", 2, 3600, 1200
    ),
    "label-studio-postgres-walg-backup": Retries(
        "vision/label-studio/k8s/label-studio-postgres-walg.yaml", 2, 3600, 1200
    ),
    "map-postgis-west-walg-backup": Retries("map/k8s/postgis-west-walg.yaml", 2, 21600, 7200),
    "thingsboard-native-postgres-walg-backup": Retries(
        "sensors/thingsboard/k8s/native/postgres-walg.yaml", 2, 21600, 7200
    ),
    "thingsboard-timescaledb-walg-backup": Retries(
        "sensors/influxdb/runtime/timescaledb-walg.yaml", 2, 32400, 10800
    ),
}


def _job(name: str) -> dict[str, Any]:
    """Return the Job spec of one backup CronJob from its manifest, including List items."""
    documents = manifest_documents(ROOT / RETRIES[name].manifest)
    (cronjob,) = [
        item
        for document in documents
        for item in (document.get("items") or [document])
        if item.get("kind") == "CronJob" and item["metadata"]["name"] == name
    ]
    return cronjob["spec"]["jobTemplate"]["spec"]


@pytest.mark.parametrize("name", sorted(RETRIES))
def test_each_backup_has_its_retry_count_and_deadline(name: str) -> None:
    """The Job retries a failed Pod, and an evicted Pod does not count as a failure."""
    job = _job(name)

    assert job["backoffLimit"] == RETRIES[name].backoff_limit
    assert job["activeDeadlineSeconds"] == RETRIES[name].deadline
    if RETRIES[name].evictions:
        assert job["podFailurePolicy"] == EVICTION_IGNORED
        assert job["template"]["spec"]["restartPolicy"] == "Never"
    else:
        assert "podFailurePolicy" not in job


@pytest.mark.parametrize("name", sorted(name for name, row in RETRIES.items() if row.slot))
def test_each_try_of_a_backup_ends_in_its_slot(name: str) -> None:
    """A stalled Pod ends 60 s before the end of its slot, so the Job can try again."""
    row = RETRIES[name]
    assert row.slot is not None

    assert row.deadline == row.slot * (row.backoff_limit + 1)
    assert row.slot >= 1200
    assert _job(name)["template"]["spec"]["activeDeadlineSeconds"] == row.slot - 60
