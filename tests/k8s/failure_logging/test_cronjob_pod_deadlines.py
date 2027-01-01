"""Keep the log of a CronJob run that stalls until its deadline.

At the Job deadline the Job controller deletes the running Pod, so the failed-Job archive finds
no Pod log. A shorter Pod deadline lets the kubelet end a stalled Pod first. The Pod stays
``Failed``, and the archive copies its log. The alerts keep reading the Job deadline.

The kubelet sends SIGTERM at the Pod deadline and SIGKILL after the grace period. On December
27 the Pacific mirror had a grace period of 60 s and a Pod deadline 60 s below its Job
deadline, so the Job controller deleted the Pod before the hard kill, and its log was lost.

A backup that retries a stalled Pod splits its Job deadline into one equal slot for each try,
and its Pod deadline ends before the end of the first slot. On December 30 a stalled pull held
the ThingsBoard dump Pod until its Job deadline, so the Job could not try again.
``tests/storage/test_backup_retries.py`` gives the slot of each backup.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from dev.tools.python_sources import tracked_source_paths
from k8s.images.pull_budget import load_sizes, pod_pull_budget_seconds

ROOT = Path(__file__).resolve().parents[3]
POD_DEADLINE_MARGIN_SECONDS = 60
# The time between the hard kill of the kubelet and the Job deadline.
KILL_TO_JOB_DEADLINE_SECONDS = 30
# A Pod deadline counts the image pulls. From December 23 to 27 a slow node pulled one of our
# images in 4 to 6 minutes, and the deadline ended short runs before they started. Each image
# of the Pod gets its pull budget of the Pod deadline: 270 s each until January 1, 2027, when
# the budget began to follow the size of the image (``k8s.images.pull_budget``).
SIZES = load_sizes()


def _cronjobs(document: Any) -> list[dict[str, Any]]:
    """Return the CronJobs of one YAML document, including the items of a ``List``."""
    if not isinstance(document, dict):
        return []
    if document.get("kind") == "List":
        return [item for item in document.get("items") or [] if item.get("kind") == "CronJob"]
    return [document] if document.get("kind") == "CronJob" else []


def _running_cronjobs() -> dict[str, tuple[str, dict[str, Any]]]:
    """Return the Job spec of each running tracked CronJob, by name, with its file.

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
            if spec.get("suspend") is True or "template" not in job:
                continue
            name = document["metadata"]["name"]
            found[name] = (path.relative_to(ROOT).as_posix(), job)
    return found


def _deadline_cronjobs() -> dict[str, tuple[str, dict[str, Any]]]:
    """Return each running tracked CronJob with a Job deadline, by name, with its file."""

    return {
        name: (file, job)
        for name, (file, job) in _running_cronjobs().items()
        if isinstance(job.get("activeDeadlineSeconds"), int)
    }


def _margin(job: dict[str, Any]) -> int:
    """Return the gap that lets the hard kill end the Pod before its deadline ends."""

    grace = job["template"]["spec"].get("terminationGracePeriodSeconds", 30)
    return max(POD_DEADLINE_MARGIN_SECONDS, grace + KILL_TO_JOB_DEADLINE_SECONDS)


def _pod_deadline(job: dict[str, Any]) -> int:
    """Return the Pod deadline that lets the hard kill end the Pod before the Job deadline."""

    return job["activeDeadlineSeconds"] - _margin(job)


def _pod_deadlines(job: dict[str, Any]) -> set[int]:
    """Return the allowed Pod deadlines: one try, or one slot for each try of the Job."""

    tries = job.get("backoffLimit", 6) + 1
    allowed = {_pod_deadline(job)}
    if tries > 1 and job["activeDeadlineSeconds"] % tries == 0:
        allowed.add(job["activeDeadlineSeconds"] // tries - _margin(job))
    return allowed


def test_each_running_cronjob_has_a_job_and_a_pod_deadline() -> None:
    """Give each running CronJob both deadlines, so a Pod that never starts ends its run.

    Without them a Pod that waits for an image without end keeps its Job active, and with
    ``concurrencyPolicy: Forbid`` no later run starts. Six restart CronJobs had no deadline
    until January 1, 2027.
    """

    missing = {
        f"{name} in {file}": (
            job.get("activeDeadlineSeconds"),
            job["template"]["spec"].get("activeDeadlineSeconds"),
        )
        for name, (file, job) in _running_cronjobs().items()
        if not isinstance(job.get("activeDeadlineSeconds"), int)
        or not isinstance(job["template"]["spec"].get("activeDeadlineSeconds"), int)
    }

    assert missing == {}


def test_cronjob_pods_end_before_their_job_deadline() -> None:
    """Give each CronJob with a Job deadline a Pod deadline that ends before it.

    The gap is 60 s, or the grace period and 30 s when that is longer. It comes before the Job
    deadline, or before the end of the first slot when each try has a slot.
    """

    wrong = {
        f"{name} in {file}": (
            job["template"]["spec"].get("activeDeadlineSeconds"),
            sorted(_pod_deadlines(job)),
        )
        for name, (file, job) in _deadline_cronjobs().items()
        if job["template"]["spec"].get("activeDeadlineSeconds") not in _pod_deadlines(job)
    }

    assert wrong == {}


def _images(job: dict[str, Any]) -> set[str]:
    """Return the images that a Pod of the Job pulls."""
    pod = job["template"]["spec"]
    containers = (pod.get("initContainers") or []) + (pod.get("containers") or [])
    return {container["image"] for container in containers}


def test_cronjob_pods_wait_out_a_slow_pull_of_each_image() -> None:
    """Give each Pod deadline the pull budgets of its images, so a slow pull ends late.

    A pull past its budget is a stall, which the stalled-pull recovery handles, so the Pod
    deadline must not end a pull before then.
    """

    short = {
        f"{name} in {file}": (
            job["template"]["spec"].get("activeDeadlineSeconds"),
            pod_pull_budget_seconds(_images(job), SIZES),
        )
        for name, (file, job) in _deadline_cronjobs().items()
        if (job["template"]["spec"].get("activeDeadlineSeconds") or 0)
        < pod_pull_budget_seconds(_images(job), SIZES)
    }

    assert short == {}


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
