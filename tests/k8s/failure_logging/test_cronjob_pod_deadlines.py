"""Keep the log of a CronJob run that stalls until its deadline.

At the Job deadline the Job controller deletes the running Pod, so the failed-Job archive finds
no Pod log. A Pod deadline 60 s shorter lets the kubelet end a stalled Pod first. The Pod stays
``Failed``, and the archive copies its log. The alerts keep reading the Job deadline.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from dev.tools.python_sources import tracked_source_paths

ROOT = Path(__file__).resolve().parents[3]
POD_DEADLINE_MARGIN_SECONDS = 60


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


def test_cronjob_pods_end_before_their_job_deadline() -> None:
    """Give each CronJob with a Job deadline a Pod deadline 60 s below it."""

    wrong = {
        f"{name} in {file}": (
            job["template"]["spec"].get("activeDeadlineSeconds"),
            job["activeDeadlineSeconds"] - POD_DEADLINE_MARGIN_SECONDS,
        )
        for name, (file, job) in _deadline_cronjobs().items()
        if job["template"]["spec"].get("activeDeadlineSeconds")
        != job["activeDeadlineSeconds"] - POD_DEADLINE_MARGIN_SECONDS
    }

    assert wrong == {}


def test_the_scan_finds_the_cronjobs_that_left_no_log_on_december_20() -> None:
    """Find the CronJobs whose runs left no log at their Job deadline, and the List items."""

    assert {
        "ihv-chirpstack-archive-backup-deadman",
        "ihv-prometheus-alert-email",
        "ihv-failed-job-archive",
        "influxdb-backup",
    } <= _deadline_cronjobs().keys()
