"""Admit media reports from Dagster's queue before Kubernetes clocks start."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from dagster import (  # type: ignore[import-not-found]
    DagsterRunStatus,
    DefaultSensorStatus,
    RunsFilter,
    SkipReason,
    sensor,
)
from dagster._core.run_coordinator.queued_run_coordinator import (  # type: ignore[import-not-found]
    QueuedRunCoordinator,
)

from ingestion.review.review_action_s3_config import review_action_s3_runtime
from storage.s3.s3_client import build_s3_client
from storage.scripts.s3_operation_lock import (
    OperationLockSettings,
    enqueue_operation_lock,
    operation_lock_is_ready,
    release_operation_lock,
)
from storage.scripts.s3_operation_lock_stores import Boto3OperationLockStore
from common.values.time_helpers import parse_aware_rfc3339_utc


REPORT_JOBS = {
    "operator_review_table_job",
    "standalone_sorted_media_metadata_report_job",
}
WAIT_TAG = "ihv/media-inventory-wait"
TOKEN_TAG = "ihv/media-inventory-token"
START_DEADLINE_TAG = "ihv/media-report-start-deadline"
QUEUE_WAIT_SECONDS = 86400
PROCESSING_LEASE_SECONDS = 46800
PROCESSING_SECONDS = 43200
RUN_SLOT_WAIT_SECONDS = PROCESSING_LEASE_SECONDS - PROCESSING_SECONDS


class MediaReportRunCoordinator(QueuedRunCoordinator):
    """Keep report runs queued until the admission sensor owns their S3 ticket."""

    def submit_run(self, context: Any) -> Any:
        """Apply the admission gate to scheduled, manual, and reexecuted reports."""
        run = context.dagster_run
        if run.job_name in REPORT_JOBS and run.status == DagsterRunStatus.NOT_STARTED:
            self._instance.add_run_tags(
                run.run_id, {WAIT_TAG: "true", TOKEN_TAG: "", START_DEADLINE_TAG: ""}
            )
        return super().submit_run(context)

    def get_run_queue_config(self) -> Any:
        """Enforce the closed admission gate regardless of optional instance settings."""
        config = super().get_run_queue_config()
        limits = list(config.tag_concurrency_limits or [])
        limits.append({"key": WAIT_TAG, "value": "true", "limit": 0})
        return config._replace(tag_concurrency_limits=limits)


def report_lock_store() -> Boto3OperationLockStore:
    """Bind report queue operations to the configured shared S3 inventory."""
    settings = OperationLockSettings.from_environment()
    return Boto3OperationLockStore(
        build_s3_client(
            replace(
                review_action_s3_runtime(None),
                connect_timeout=5,
                read_timeout=10,
                max_attempts=1,
                retry_mode="standard",
            )
        ),
        bucket=settings.bucket,
        key=settings.key,
    )


def advance_report_queue(
    instance: Any,
    store: Any,
    now: datetime,
    writers_stopped: Callable[[str], bool] = lambda _run_id: False,
) -> int:
    """Poll durable tickets once; only admitted runs become eligible for launch."""
    admitted = 0
    records = instance.get_run_records(
        filters=RunsFilter(statuses=[DagsterRunStatus.QUEUED], tags={WAIT_TAG: "true"}),
        ascending=True,
        limit=25,
    )
    for record in records:
        run = record.dagster_run
        if run.job_name not in REPORT_JOBS:
            continue
        token = f"dagster-{run.run_id}"
        created = record.create_timestamp
        created = (
            created.replace(tzinfo=timezone.utc)
            if created.tzinfo is None
            else created.astimezone(timezone.utc)
        )
        deadline = created + timedelta(seconds=QUEUE_WAIT_SECONDS)
        if now >= deadline:
            instance.report_run_failed(
                run, message="Media inventory queue wait exceeded 24 hours."
            )
            release_operation_lock(store, token)
            continue
        enqueue_operation_lock(
            store,
            token=token,
            operation="media-report",
            owner=f"dagster:{run.run_id}",
            expires_at=deadline + timedelta(seconds=PROCESSING_LEASE_SECONDS),
        )
        if operation_lock_is_ready(store, token, now):
            candidate = store.read(token)
            if candidate is None:
                continue
            start_deadline = min(
                now + timedelta(seconds=RUN_SLOT_WAIT_SECONDS),
                parse_aware_rfc3339_utc(str(candidate["expires_at"]))
                - timedelta(seconds=PROCESSING_SECONDS),
            )
            instance.add_run_tags(
                run.run_id,
                {
                    TOKEN_TAG: token,
                    WAIT_TAG: "false",
                    START_DEADLINE_TAG: start_deadline.isoformat(),
                },
            )
            admitted += 1
    for run in instance.get_runs(
        filters=RunsFilter(statuses=[DagsterRunStatus.QUEUED], tags={WAIT_TAG: "false"}),
    ):
        deadline_text = run.tags.get(START_DEADLINE_TAG)
        if (
            run.job_name in REPORT_JOBS
            and deadline_text
            and now >= parse_aware_rfc3339_utc(deadline_text)
        ):
            instance.report_run_failed(
                run, message="Report run-slot queue deadline passed before launch."
            )
    # An admitted run can leave workers behind. Confirm their termination before release.
    for candidate in store.list():
        owner = str(candidate.get("owner", ""))
        if not owner.startswith("dagster:"):
            continue
        run = instance.get_run_by_id(owner.removeprefix("dagster:"))
        if (
            run
            and run.is_finished
            and (run.tags.get(WAIT_TAG) == "true" or writers_stopped(run.run_id))
        ):
            release_operation_lock(store, str(candidate["token"]))
    return admitted


def report_writers_stopped(run_id: str) -> bool:
    """Require terminal Jobs and pods before recovering a finished report's ticket."""
    from kubernetes import client, config

    config.load_incluster_config()
    selector = f"dagster/run-id={run_id}"
    jobs = (
        client.BatchV1Api()
        .list_namespaced_job("ihv-cenic", label_selector=selector, _request_timeout=(5, 15))
        .items
    )
    pods = (
        client.CoreV1Api()
        .list_namespaced_pod("ihv-cenic", label_selector=selector, _request_timeout=(5, 15))
        .items
    )
    return all(
        job.status is not None
        and any(
            c.type in {"Complete", "Failed"} and c.status == "True"
            for c in (job.status.conditions or [])
        )
        for job in jobs
    ) and all(
        pod.status is not None and pod.status.phase in ("Succeeded", "Failed") for pod in pods
    )


def build_media_report_queue_sensor() -> Any:
    """Keep lock polling in the daemon while report run and step pods do not exist."""

    @sensor(
        name="media_report_queue_sensor",
        minimum_interval_seconds=15,
        default_status=DefaultSensorStatus.RUNNING,
    )
    def media_report_queue_sensor(context):
        count = advance_report_queue(
            context.instance,
            report_lock_store(),
            datetime.now(timezone.utc),
            writers_stopped=report_writers_stopped,
        )
        return SkipReason(f"Admitted {count} media report runs from the inventory queue.")

    return media_report_queue_sensor
