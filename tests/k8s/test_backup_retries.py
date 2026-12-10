"""Daily backups that are safe to run again retry a failed Pod within their deadline.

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

Node remediation evicts the Pod from a failed node. That Pod is not a failure.
"""

from pathlib import Path
from typing import NamedTuple

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


class Retries(NamedTuple):
    """The manifest of a backup CronJob, its retry count, and its Job deadline in seconds."""

    manifest: str
    backoff_limit: int
    deadline: int


RETRIES = {
    "map-dagster-artifacts-east": Retries("dagster-artifacts-east.yaml", 6, 64800),
    "regional-s3-artifacts-central": Retries("regional-s3-artifacts.yaml", 6, 43200),
    "regional-s3-artifacts-east": Retries("regional-s3-artifacts.yaml", 6, 43200),
    "qdrant-snapshot-east": Retries("qdrant-snapshot-east.yaml", 2, 1800),
    "cvat-backend-backup-west": Retries("cvat-backend-backup.yaml", 1, 900),
    "cvat-backend-backup-central": Retries("cvat-backend-backup.yaml", 1, 900),
    "cvat-backend-backup-east": Retries("cvat-backend-backup.yaml", 1, 900),
    "cvat-coordinated-backup-east": Retries("cvat-coordinated-backup.yaml", 2, 10800),
}


def _job(name: str) -> dict:
    """Return the Job spec of one backup CronJob from its manifest."""
    manifest = ROOT / "storage/k8s" / RETRIES[name].manifest
    for document in yaml.safe_load_all(manifest.read_text()):
        if document and document["kind"] == "CronJob" and document["metadata"]["name"] == name:
            return document["spec"]["jobTemplate"]["spec"]
    raise AssertionError(f"{name} is not in {manifest}")


@pytest.mark.parametrize("name", sorted(RETRIES))
def test_each_daily_backup_has_its_retry_count_and_deadline(name: str) -> None:
    """The Job retries a failed Pod, and an evicted Pod does not count as a failure."""
    job = _job(name)

    assert job["backoffLimit"] == RETRIES[name].backoff_limit
    assert job["activeDeadlineSeconds"] == RETRIES[name].deadline
    assert job["podFailurePolicy"] == {
        "rules": [
            {
                "action": "Ignore",
                "onPodConditions": [{"type": "DisruptionTarget", "status": "True"}],
            }
        ]
    }
    assert job["template"]["spec"]["restartPolicy"] == "Never"
