"""Keep the log of a CronJob run that stalls until its deadline.

At the Job deadline the Job controller deletes the running Pod, so the failed-Job archive finds
no Pod log. A shorter Pod deadline lets the kubelet end a stalled Pod first. The Pod stays
``Failed``, and the archive copies its log. The alerts keep reading the Job deadline.

The kubelet sends SIGTERM at the Pod deadline and SIGKILL after the grace period. On December
27 the Pacific mirror had a grace period of 60 s and a Pod deadline 60 s below its Job
deadline, so the Job controller deleted the Pod before the hard kill, and its log was lost.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from dev.tools.python_sources import tracked_source_paths

ROOT = Path(__file__).resolve().parents[3]
POD_DEADLINE_MARGIN_SECONDS = 60
# The time between the hard kill of the kubelet and the Job deadline.
KILL_TO_JOB_DEADLINE_SECONDS = 30


def _cronjobs(document: Any) -> list[dict[str, Any]]:
    """Return the CronJobs of one YAML document, including the items of a ``List``."""
    if not isinstance(document, dict):
        return []
    if document.get("kind") == "List":
        return [item for item in document.get("items") or [] if item.get("kind") == "CronJob"]
    return [document] if document.get("kind") == "CronJob" else []


def _deadline_cronjobs() -> dict[str, tuple[str, dict[str, Any]]]:
    """Return each running tracked CronJob with a Job deadline, by name, with its file.

    A suspended CronJob is a hold and stays as it is. A patch without a Job template is not
    a whole CronJob.
    """

    found: dict[str, tuple[str, dict[str, Any]]] = {}
    for path in tracked_source_paths(ROOT, "*.yaml"):
        try:
            documents = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        except yaml.YAMLError:
            continue
        for document in (cron for value in documents for cron in _cronjobs(value)):
            spec = document.get("spec") or {}
            job = (spec.get("jobTemplate") or {}).get("spec") or {}
            deadline = job.get("activeDeadlineSeconds")
            if (
                spec.get("suspend") is True
                or "template" not in job
                or not isinstance(deadline, int)
            ):
                continue
            name = document["metadata"]["name"]
            found[name] = (path.relative_to(ROOT).as_posix(), job)
    return found


def _pod_deadline(job: dict[str, Any]) -> int:
    """Return the Pod deadline that lets the hard kill end the Pod before the Job deadline."""

    grace = job["template"]["spec"].get("terminationGracePeriodSeconds", 30)
    margin = max(POD_DEADLINE_MARGIN_SECONDS, grace + KILL_TO_JOB_DEADLINE_SECONDS)
    return job["activeDeadlineSeconds"] - margin


def test_cronjob_pods_end_before_their_job_deadline() -> None:
    """Give each CronJob with a Job deadline a Pod deadline that ends before it.

    The gap is 60 s, or the grace period and 30 s when that is longer.
    """

    wrong = {
        f"{name} in {file}": (
            job["template"]["spec"].get("activeDeadlineSeconds"),
            _pod_deadline(job),
        )
        for name, (file, job) in _deadline_cronjobs().items()
        if job["template"]["spec"].get("activeDeadlineSeconds") != _pod_deadline(job)
    }

    assert wrong == {}


def test_the_pacific_mirror_gets_its_hard_kill_before_its_job_deadline() -> None:
    """Give the Pacific mirror, which lost its log on December 27, a gap of 90 s."""

    file, job = _deadline_cronjobs()["ihv-data-mirror-pacific"]

    assert file == "storage/k8s/ihv-data-cephfs-pacific-mirror.yaml"
    assert (
        job["activeDeadlineSeconds"] - job["template"]["spec"]["activeDeadlineSeconds"] == 90
    )


def test_the_scan_finds_the_cronjobs_that_left_no_log_on_december_20() -> None:
    """Find the CronJobs whose runs left no log at their Job deadline, and the List items."""

    assert {
        "ihv-chirpstack-archive-backup-deadman",
        "ihv-prometheus-alert-email",
        "ihv-failed-job-archive",
        "influxdb-backup",
    } <= _deadline_cronjobs().keys()
