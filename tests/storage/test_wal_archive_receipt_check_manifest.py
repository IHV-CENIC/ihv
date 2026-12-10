"""Keep the WAL archive receipt CronJob in step with the archived cluster manifests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from storage.recovery import wal_archive_receipt_check as receipt

ROOT = Path(__file__).resolve().parents[2]


def _cluster_backup(path: str, name: str) -> dict[str, Any]:
    documents = yaml.safe_load_all((ROOT / path).read_text())
    cluster = next(
        d
        for d in documents
        if isinstance(d, dict) and d.get("kind") == "Cluster" and d["metadata"]["name"] == name
    )
    return cluster["spec"]["backup"]["barmanObjectStore"]


def test_cronjob_checks_each_archived_cluster_with_its_own_settings():
    """Each archived cluster manifest and the check name the same path and endpoint."""
    cronjob = yaml.safe_load((ROOT / "storage/k8s/wal-archive-receipt-check.yaml").read_text())
    template = cronjob["spec"]["jobTemplate"]["spec"]["template"]
    container = template["spec"]["containers"][0]
    env = {item["name"]: item for item in container["env"]}
    archives = receipt.parse_archives(env["WAL_ARCHIVES"]["value"])
    clusters = {
        "ihv-alert-audit-postgres": (
            "k8s/monitoring/alert-audit-postgres.yaml",
            "ihv-alert-audit-postgres-metrics",
        ),
        "map-postgis-west-recovery-20261002": (
            "map/k8s/postgis-west-recovery-20261002.yaml",
            "map-postgis-west-metrics",
        ),
        "thingsboard-native-postgres": (
            "sensors/thingsboard/k8s/native/00-postgres.yaml",
            "thingsboard-native-postgres-metrics",
        ),
    }
    assert sorted(archive.cluster for archive in archives) == sorted(clusters)
    for archive in archives:
        path, service = clusters[archive.cluster]
        store = _cluster_backup(path, archive.cluster)
        assert archive.destination_path == store["destinationPath"]
        assert archive.endpoint_url == store["endpointURL"]
        assert "serverName" not in store
        assert archive.service == service
    assert {
        name: env[name]["valueFrom"]["secretKeyRef"]
        for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")
    } == {
        "AWS_ACCESS_KEY_ID": {"name": "s3-credentials", "key": "AWS_ACCESS_KEY_ID"},
        "AWS_SECRET_ACCESS_KEY": {"name": "s3-credentials", "key": "AWS_SECRET_ACCESS_KEY"},
    }
    assert container["command"] == [
        "python3",
        "-u",
        "-m",
        "storage.recovery.wal_archive_receipt_check",
    ]
    assert container["image"].startswith(
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-alert-audit-backup@sha256:"
    )
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert template["spec"]["automountServiceAccountToken"] is False
    # The daily data-protection check selects these Jobs by this label.
    assert template["metadata"]["labels"]["app.kubernetes.io/part-of"] == "ihv-data-protection"
    assert cronjob["metadata"]["labels"]["app.kubernetes.io/part-of"] == "ihv-data-protection"
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"


def test_job_deadline_leaves_the_pod_time_to_start():
    """The run limit must end a slow run, because the Job deadline deletes the Pod log."""
    cronjob = yaml.safe_load((ROOT / "storage/k8s/wal-archive-receipt-check.yaml").read_text())
    deadline = cronjob["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"]
    # A Pod waited 4 minutes to start on December 9. The next run starts 15 minutes later.
    assert receipt.RUN_SECONDS + 300 <= deadline < 900
