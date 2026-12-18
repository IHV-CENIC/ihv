"""Admit media reports from Dagster's queue before Kubernetes clocks start."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from dagster import (  # type: ignore[import-not-found]
    DagsterEventType,
    DagsterRunStatus,
    DefaultSensorStatus,
    RunRequest,
    RunsFilter,
    SkipReason,
    sensor,
)
from dagster._core.run_coordinator.queued_run_coordinator import (  # type: ignore[import-not-found]
    QueuedRunCoordinator,
)

from ingestion.storage.s3_clients import DEFAULT_PROFILE, s3_runtime
from common.s3.client import build_s3_client
from storage.scripts.locks.s3_operation_lock import (
    OperationLockSettings,
    enqueue_operation_lock,
    operation_lock_is_ready,
    release_operation_lock,
)
from storage.scripts.locks.s3_operation_lock_stores import Boto3OperationLockStore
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
# The manual requeue tool sets the same tag, so either kind of retry blocks the other.
RETRY_OF_TAG = "ihv/regenerates_run"
# The NRP etcd refused all writes for 22 minutes on December 18. A report run that the
# Kubernetes API refused at launch gets one retry after a longer wait. An older failure stays
# failed, also after a deploy of this code.
LAUNCH_RETRY_WAIT_SECONDS = 3600
LAUNCH_RETRY_WINDOW_SECONDS = 21600
LAUNCH_REFUSALS = {"DagsterK8sAPIRetryLimitExceeded"}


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
            s3_runtime(
                replace(
                    DEFAULT_PROFILE, read_timeout=10, max_attempts=1, retry_mode="standard"
                )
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


def _refused_at_launch(instance: Any, run_id: str) -> bool:
    """Return True if the run left the queue and the API refused to create its worker Job."""
    records = instance.get_records_for_run(
        run_id,
        of_type={
            DagsterEventType.RUN_STARTING,
            DagsterEventType.RUN_START,
            DagsterEventType.ENGINE_EVENT,
        },
    ).records
    kinds: set[Any] = set()
    refused = False
    for record in records:
        event = record.event_log_entry.dagster_event
        if event is None:
            continue
        kinds.add(event.event_type)
        if event.event_type == DagsterEventType.ENGINE_EVENT:
            error = event.engine_event_data.error
            refused = refused or (error is not None and error.cls_name in LAUNCH_REFUSALS)
    return (
        refused
        and DagsterEventType.RUN_STARTING in kinds
        and DagsterEventType.RUN_START not in kinds
    )


def launch_retry_requests(instance: Any, now: datetime) -> list[Any]:
    """Request one retry of each report run that the Kubernetes API refused at launch.

    A run qualifies from 1 to 6 hours after its failure. A retry, or a run that a newer run of
    the same job replaces, gets no retry. The retry enters the inventory queue like any report.
    """
    window = timedelta(seconds=LAUNCH_RETRY_WINDOW_SECONDS)
    requests = []
    for record in instance.get_run_records(
        filters=RunsFilter(statuses=[DagsterRunStatus.FAILURE], updated_after=now - window)
    ):
        run = record.dagster_run
        if run.job_name not in REPORT_JOBS or RETRY_OF_TAG in run.tags or not record.end_time:
            continue
        age = now - datetime.fromtimestamp(record.end_time, timezone.utc)
        if not timedelta(seconds=LAUNCH_RETRY_WAIT_SECONDS) <= age <= window:
            continue
        (newest,) = instance.get_run_records(
            filters=RunsFilter(job_name=run.job_name), limit=1
        )
        if newest.dagster_run.run_id != run.run_id or not _refused_at_launch(
            instance, run.run_id
        ):
            continue
        requests.append(
            RunRequest(
                run_key=f"launch-retry-{run.run_id}",
                job_name=run.job_name,
                run_config=run.run_config,
                tags={RETRY_OF_TAG: run.run_id},
            )
        )
    return requests


def build_media_report_retry_sensor(jobs: list[Any]) -> Any:
    """Retry a report run once when the Kubernetes API refused to create its worker Job."""

    @sensor(
        name="media_report_launch_retry_sensor",
        minimum_interval_seconds=300,
        default_status=DefaultSensorStatus.RUNNING,
        jobs=jobs,
    )
    def media_report_launch_retry_sensor(context):
        requests = launch_retry_requests(context.instance, datetime.now(timezone.utc))
        return requests or SkipReason("No report run waits for a launch retry.")

    return media_report_launch_retry_sensor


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
