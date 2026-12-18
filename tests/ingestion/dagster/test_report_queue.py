"""Exercise admission through the real Dagster queue and shared S3 lease owner."""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytest.importorskip("dagster")
from dagster._core.events.log import EventLogEntry
from dagster._core.remote_origin import (
    RegisteredCodeLocationOrigin,
    RemoteJobOrigin,
    RemoteRepositoryOrigin,
)
from dagster._core.run_coordinator.base import SubmitRunContext
from dagster._utils.tags import TagConcurrencyLimitsCounter

from dagster import DagsterEvent, DagsterEventType, DagsterInstance, DagsterRunStatus
from ingestion.dagster import dagster_report_queue as queue


class Store:
    """Preserve immutable server ordering across sensor restarts."""

    def __init__(self):
        self.payloads = {}
        self.created = 0
        self.now = datetime.now(timezone.utc) - timedelta(seconds=3)

    def read(self, token):
        return self.payloads.get(token)

    def create(self, payload, token):
        self.created += 1
        self.payloads[token] = {
            **json.loads(payload),
            "_s3_last_modified": self.now.isoformat(),
        }

    def list(self):
        return list(self.payloads.values())

    def delete(self, token, version_id=None):
        self.payloads.pop(token, None)


def submit(instance, job="operator_review_table_job"):
    """Use production coordinator submission instead of manually setting queue tags."""
    coordinator = queue.MediaReportRunCoordinator()
    coordinator.register_instance(instance)
    run = instance.create_run_for_job(
        __import__("dagster").job(name=job)(lambda: None),
        remote_job_origin=RemoteJobOrigin(
            RemoteRepositoryOrigin(RegisteredCodeLocationOrigin("test"), "repository"),
            job,
        ),
    )
    run = coordinator.submit_run(SubmitRunContext(run, None))
    return coordinator, run


def test_queue_blocks_pods_until_inventory_is_free():
    """A report waits in QUEUED, survives another tick, then passes the real tag gate."""
    with DagsterInstance.ephemeral() as instance:
        coordinator, run = submit(instance)
        store = Store()
        store.payloads["upload"] = {
            "token": "upload",
            "owner": "studio",
            "expires_at": "9999-12-31T23:59:59+00:00",
            "_s3_last_modified": "2020-01-01T00:00:00+00:00",
        }
        now = datetime.now(timezone.utc)
        assert queue.advance_report_queue(instance, store, now) == 0
        assert queue.advance_report_queue(instance, store, now + timedelta(hours=5)) == 0
        assert store.created == 1
        waiting = instance.get_run_by_id(run.run_id)
        assert waiting.status == DagsterRunStatus.QUEUED
        limits = coordinator.get_run_queue_config().tag_concurrency_limits
        assert TagConcurrencyLimitsCounter(limits, []).is_blocked(waiting)
        store.delete("upload")
        assert queue.advance_report_queue(instance, store, now + timedelta(hours=5)) == 1
        admitted = instance.get_run_by_id(run.run_id)
        assert not TagConcurrencyLimitsCounter(limits, []).is_blocked(admitted)
        assert admitted.tags[queue.TOKEN_TAG] == f"dagster-{run.run_id}"
        assert admitted.status == DagsterRunStatus.QUEUED


def test_queue_timeout_releases_only_its_ticket():
    """Queue timeout does not kill a worker or release the active uploader."""
    with DagsterInstance.ephemeral() as instance:
        _, run = submit(instance)
        store = Store()
        store.payloads["upload"] = {
            "token": "upload",
            "owner": "studio",
            "expires_at": "9999-12-31T23:59:59+00:00",
            "_s3_last_modified": "2020-01-01T00:00:00+00:00",
        }
        now = datetime.now(timezone.utc)
        queue.advance_report_queue(instance, store, now)
        queue.advance_report_queue(instance, store, now + timedelta(hours=25))
        assert instance.get_run_by_id(run.run_id).status == DagsterRunStatus.FAILURE
        assert set(store.payloads) == {"upload"}


def test_terminal_run_requires_worker_termination_before_release():
    """Failed Dagster status alone must not release a ticket under active workers."""
    with DagsterInstance.ephemeral() as instance:
        _, run = submit(instance)
        store = Store()
        queue.advance_report_queue(instance, store, datetime.now(timezone.utc))
        instance.report_run_failed(run)
        queue.advance_report_queue(instance, store, datetime.now(timezone.utc))
        assert store.payloads
        queue.advance_report_queue(instance, store, datetime.now(timezone.utc), lambda _: True)
        assert not store.payloads


def test_unrelated_jobs_do_not_enter_inventory_queue():
    """A job outside the report queue gets no inventory wait tag."""
    with DagsterInstance.ephemeral() as instance:
        _, run = submit(instance, "unrelated_job")
        assert queue.WAIT_TAG not in run.tags


def test_admitted_step_uses_ticket_without_waiting(monkeypatch):
    """An admitted step uses its run's ticket at once and rejects a ticket of another run."""
    from ingestion.dagster.reports import coordination

    store = Store()
    token = "owned"
    store.payloads[token] = {
        "token": token,
        "owner": "dagster:run",
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=13)).isoformat(),
        "_s3_last_modified": store.now.isoformat(),
    }
    monkeypatch.setattr(coordination, "Boto3OperationLockStore", lambda *a, **kw: store)
    monkeypatch.setattr(coordination, "s3_client", lambda _: None)
    monkeypatch.setattr(
        coordination, "acquire_operation_lock", Mock(side_effect=AssertionError("waited"))
    )
    context = SimpleNamespace(
        run_id="run", dagster_run=SimpleNamespace(tags={queue.TOKEN_TAG: token}), log=Mock()
    )
    assert coordination.acquire_report_operation_lock(context, "report") == token
    store.payloads[token]["owner"] = "dagster:another-run"
    with pytest.raises(RuntimeError, match="admission lease"):
        coordination.acquire_report_operation_lock(context, "report")


def test_canceled_waiter_releases_without_worker_probe():
    """A canceled run that never passed admission cannot own a running worker."""
    with DagsterInstance.ephemeral() as instance:
        _, run = submit(instance)
        store = Store()
        store.now = datetime.now(timezone.utc)
        queue.advance_report_queue(instance, store, store.now)
        instance.report_run_canceled(run)
        probe = Mock(side_effect=AssertionError("unlaunched run needed a worker probe"))
        queue.advance_report_queue(instance, store, store.now, probe)
        assert not store.payloads


@pytest.mark.parametrize(
    "job_terminal,pod_phase,expected",
    [
        (False, "Succeeded", False),
        (True, "Running", False),
        (True, "Pending", False),
        (True, "Failed", True),
    ],
)
def test_recovery_requires_both_jobs_and_pods_to_stop(
    monkeypatch, job_terminal, pod_phase, expected
):
    """A terminal pod alone does not exclude a future Kubernetes Job retry."""
    from kubernetes import client, config

    monkeypatch.setattr(config, "load_incluster_config", lambda: None)
    batch, core = Mock(), Mock()
    batch.list_namespaced_job.return_value.items = [
        SimpleNamespace(
            status=SimpleNamespace(
                conditions=[SimpleNamespace(type="Complete", status="True")]
                if job_terminal
                else []
            )
        )
    ]
    core.list_namespaced_pod.return_value.items = [
        SimpleNamespace(status=SimpleNamespace(phase=pod_phase))
    ]
    monkeypatch.setattr(client, "BatchV1Api", lambda: batch)
    monkeypatch.setattr(client, "CoreV1Api", lambda: core)
    assert queue.report_writers_stopped("run") is expected
    assert batch.list_namespaced_job.call_args.kwargs["label_selector"] == "dagster/run-id=run"


def test_admitted_queue_wait_has_its_own_deadline():
    """A run without a normal slot fails after one hour and retains unverified writers."""
    with DagsterInstance.ephemeral() as instance:
        _, run = submit(instance)
        store = Store()
        now = datetime.now(timezone.utc)
        queue.advance_report_queue(instance, store, now)
        token = f"dagster-{run.run_id}"
        admitted = instance.get_run_by_id(run.run_id)
        assert datetime.fromisoformat(admitted.tags[queue.START_DEADLINE_TAG]) == (
            now + timedelta(hours=1)
        )
        queue.advance_report_queue(instance, store, now + timedelta(minutes=59))
        assert instance.get_run_by_id(run.run_id).status == DagsterRunStatus.QUEUED
        queue.advance_report_queue(instance, store, now + timedelta(hours=1))
        assert instance.get_run_by_id(run.run_id).status == DagsterRunStatus.FAILURE
        assert token in store.payloads
        queue.advance_report_queue(instance, store, now + timedelta(hours=1), lambda _: True)
        assert token not in store.payloads


def test_admission_deadline_preserves_processing_time_near_lease_expiry():
    """The slot wait shrinks when less than thirteen hours remain on the ticket."""
    with DagsterInstance.ephemeral() as instance:
        _, run = submit(instance)
        store = Store()
        now = datetime.now(timezone.utc)
        token = f"dagster-{run.run_id}"
        store.payloads[token] = {
            "token": token,
            "owner": f"dagster:{run.run_id}",
            "expires_at": (now + timedelta(hours=12, minutes=5)).isoformat(),
            "_s3_last_modified": store.now.isoformat(),
        }
        queue.advance_report_queue(instance, store, now)
        admitted = instance.get_run_by_id(run.run_id)
        assert datetime.fromisoformat(admitted.tags[queue.START_DEADLINE_TAG]) == (
            now + timedelta(minutes=5)
        )
        queue.advance_report_queue(instance, store, now + timedelta(minutes=5))
        assert instance.get_run_by_id(run.run_id).status == DagsterRunStatus.FAILURE


def test_delayed_worker_rejects_expired_slot_deadline(monkeypatch):
    """A launch racing the timeout cannot start media work with a still-valid lease."""
    from ingestion.dagster.reports import coordination

    store = Store()
    now = datetime.now(timezone.utc)
    token = "owned"
    store.payloads[token] = {
        "token": token,
        "owner": "dagster:run",
        "expires_at": (now + timedelta(hours=13)).isoformat(),
        "_s3_last_modified": store.now.isoformat(),
    }
    monkeypatch.setattr(coordination, "Boto3OperationLockStore", lambda *a, **kw: store)
    monkeypatch.setattr(coordination, "s3_client", lambda _: None)
    context = SimpleNamespace(
        run_id="run",
        dagster_run=SimpleNamespace(
            tags={queue.TOKEN_TAG: token, queue.START_DEADLINE_TAG: now.isoformat()}
        ),
        log=Mock(),
    )
    with pytest.raises(RuntimeError, match="run-slot queue deadline"):
        coordination.acquire_report_operation_lock(context, "report")
    assert token in store.payloads


def test_admitted_started_run_is_not_failed_by_slot_timeout():
    """The sensor bounds queue waiting without imposing a one-hour processing limit."""
    with DagsterInstance.ephemeral() as instance:
        _, run = submit(instance)
        store = Store()
        now = datetime.now(timezone.utc)
        queue.advance_report_queue(instance, store, now)
        instance.handle_new_event(
            EventLogEntry(
                error_info=None,
                level=20,
                user_message="Started fixture run",
                run_id=run.run_id,
                timestamp=now.timestamp(),
                dagster_event=DagsterEvent(DagsterEventType.RUN_START.value, run.job_name),
            )
        )
        queue.advance_report_queue(instance, store, now + timedelta(hours=2))
        assert instance.get_run_by_id(run.run_id).status == DagsterRunStatus.STARTED
        assert store.payloads


@pytest.mark.parametrize("missing", ["job-status", "pod-status", "pod-phase"])
def test_recovery_keeps_ticket_when_observation_is_missing(monkeypatch, missing):
    """A Job or Pod with no status or phase does not count as stopped."""
    from kubernetes import client, config

    monkeypatch.setattr(config, "load_incluster_config", lambda: None)
    job = client.V1Job(
        status=client.V1JobStatus(
            conditions=[client.V1JobCondition(type="Complete", status="True")]
        )
    )
    pod = client.V1Pod(status=client.V1PodStatus(phase="Succeeded"))
    if missing == "job-status":
        job.status = None
    elif missing == "pod-status":
        pod.status = None
    else:
        pod.status.phase = None
    monkeypatch.setattr(
        client,
        "BatchV1Api",
        lambda: SimpleNamespace(
            list_namespaced_job=lambda *args, **kwargs: client.V1JobList(items=[job])
        ),
    )
    monkeypatch.setattr(
        client,
        "CoreV1Api",
        lambda: SimpleNamespace(
            list_namespaced_pod=lambda *args, **kwargs: client.V1PodList(items=[pod])
        ),
    )
    assert not queue.report_writers_stopped("run")


def _launch(instance, run, refusal="DagsterK8sAPIRetryLimitExceeded", started=False):
    """Record the events of a dequeued report whose worker Job the API refused."""
    from dagster._core.events import EngineEventData
    from dagster._utils.error import SerializableErrorInfo

    kinds = [DagsterEventType.RUN_STARTING] + ([DagsterEventType.RUN_START] if started else [])
    for kind in kinds:
        instance.handle_new_event(
            EventLogEntry(
                error_info=None,
                level=20,
                user_message="",
                run_id=run.run_id,
                timestamp=datetime.now(timezone.utc).timestamp(),
                dagster_event=DagsterEvent(kind.value, run.job_name),
            )
        )
    error = SerializableErrorInfo(message="etcd full", stack=[], cls_name=refusal)
    instance.report_engine_event(
        "Caught an unrecoverable error while dequeuing the run.",
        instance.get_run_by_id(run.run_id),
        EngineEventData.engine_error(error),
    )
    instance.report_run_failed(instance.get_run_by_id(run.run_id))


def test_a_report_that_the_api_refused_at_launch_gets_one_retry_after_an_hour():
    """Retry the run once, with its config, after a wait longer than an etcd outage."""
    with DagsterInstance.ephemeral() as instance:
        _, run = submit(instance, job="standalone_sorted_media_metadata_report_job")
        _launch(instance, run)
        failed = datetime.now(timezone.utc)
        assert queue.launch_retry_requests(instance, failed + timedelta(minutes=30)) == []
        (request,) = queue.launch_retry_requests(instance, failed + timedelta(hours=2))
        assert request.job_name == "standalone_sorted_media_metadata_report_job"
        assert request.run_key == f"launch-retry-{run.run_id}"
        assert request.tags == {queue.RETRY_OF_TAG: run.run_id}
        assert request.run_config == run.run_config
        assert queue.launch_retry_requests(instance, failed + timedelta(hours=7)) == []


@pytest.mark.parametrize(
    "case", ["started", "other-error", "queue-timeout", "retried", "superseded", "retry"]
)
def test_a_report_that_failed_for_another_reason_gets_no_retry(case):
    """Retry only a refused launch that no newer run of its job replaces, and no retry."""
    with DagsterInstance.ephemeral() as instance:
        tags = {queue.RETRY_OF_TAG: "earlier"} if case == "retry" else {}
        _, run = submit(instance)
        if tags:
            instance.add_run_tags(run.run_id, tags)
        if case == "queue-timeout":
            now = datetime.now(timezone.utc)
            queue.advance_report_queue(instance, Store(), now + timedelta(hours=25))
        else:
            refusal = "DagsterK8sAPIRetryLimitExceeded"
            if case == "other-error":
                refusal = "DagsterK8sUnrecoverableAPIError"
            _launch(instance, run, refusal=refusal, started=case == "started")
        if case in {"retried", "superseded"}:
            _, again = submit(instance)
            if case == "retried":
                instance.add_run_tags(again.run_id, {queue.RETRY_OF_TAG: run.run_id})
        later = datetime.now(timezone.utc) + timedelta(hours=2)
        assert queue.launch_retry_requests(instance, later) == []
