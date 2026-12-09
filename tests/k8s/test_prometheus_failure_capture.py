"""Verify the batch capture queue independently of worker death and notification state."""

from http.client import IncompleteRead
import json
from pathlib import Path
import subprocess
from unittest.mock import Mock

import pytest

from k8s.monitoring import prometheus_failure_capture as capture
from k8s.monitoring import prometheus_failure_targets as targets
from k8s.monitoring.prometheus_alert_contract import alert_series_key
from k8s.runtime.k8s_service_account import KubernetesApiError
from tests.support.prometheus_alert_test_support import (
    batch_failure_alert,
    controller_rejection_event,
)


def test_controller_event_retries_after_event_expiry_and_keeps_receipt_on_read_error(
    monkeypatch,
):
    """Save the event before an upload and retry its copy after Kubernetes drops it."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    client = Mock()
    client.request.return_value = {"items": [controller_rejection_event()]}
    events = targets.controller_failure_alerts(client)
    saved = []
    receipt = '{"s3_prefix":"s3://fixture/archived/"}'

    def run(command, **_kwargs):
        assert saved[-1][capture.STATE_KEY]["pending"]
        (retried,) = saved[-1][capture.STATE_KEY]["pending"].values()
        assert retried["alert"]["native_event"] == controller_rejection_event()
        if retried["attempts"] == 1:
            raise subprocess.TimeoutExpired(command, 45)
        return subprocess.CompletedProcess(command, 0, receipt)

    run = Mock(side_effect=run)
    monkeypatch.setattr(capture.subprocess, "run", run)
    state = {}

    def persist(value):
        saved.append(json.loads(json.dumps(value)))

    assert capture.capture_job_failure_alerts(
        {}, state, controller_events=events, persist=persist
    ) == (True, True)
    state = saved[-1]
    assert capture.capture_job_failure_alerts({}, state, persist=persist) == (True, False)
    (stored,) = state[capture.STATE_KEY]["captured"].values()
    assert stored == json.loads(receipt)
    assert capture.capture_job_failure_alerts(
        {}, state, controller_events=events, persist=persist
    ) == (False, False)
    assert capture.capture_job_failure_alerts(
        {}, state, controller_events=targets.ControllerEventPage({}), persist=persist
    ) == (True, False)
    assert state[capture.STATE_KEY]["captured"] == {}
    assert run.call_count == 2


def test_controller_pages_resume_after_backlog_drains(monkeypatch):
    """Process deferred observations in a page before advancing its cursor."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    monkeypatch.setattr(capture, "_CONTROLLER_PENDING_LIMIT", 1)
    monkeypatch.setattr(capture, "_CONTROLLER_RECEIPT_LIMIT", 2)
    client = Mock()
    client.request.return_value = {
        "items": [
            controller_rejection_event("event-a"),
            controller_rejection_event("event-b"),
        ],
        "metadata": {"continue": "next"},
    }
    page = targets.controller_failure_alerts(client, cursor="first")
    assert page.cursor == "first" and page.following == "next"
    assert client.request.call_args.kwargs["query"]["continue"] == "first"
    archived = []

    def upload(command, **_kwargs):
        record = json.loads(Path(command[-1]).read_text())
        archived.append(record["labels"]["event_uid"])
        return subprocess.CompletedProcess(
            command, 0, '{"s3_prefix":"s3://fixture/archived/"}'
        )

    monkeypatch.setattr(capture.subprocess, "run", upload)
    # Newer cached receipts must leave room for the current deferred page to drain.
    later = "2026-11-26T14:52:00+00:00"
    cached = {}
    for number in range(2):
        candidate = json.loads(json.dumps(next(iter(page.alerts.values()))))
        candidate["labels"]["event_uid"] = f"later-{number}"
        stored_identity = json.dumps([*alert_series_key(candidate), later])
        cached[stored_identity] = {"s3_prefix": f"s3://fixture/archived/later-{number}/"}
    state = {capture.STATE_KEY: {"pending": {}, "captured": cached}}
    assert capture.capture_job_failure_alerts({}, state, controller_events=page) == (
        True,
        False,
    )
    assert archived == ["event-a"]
    assert capture.controller_event_cursor(state) == "first"
    assert capture.capture_job_failure_alerts({}, state, controller_events=page) == (
        True,
        False,
    )
    assert archived == ["event-a", "event-b"]
    assert capture.controller_event_cursor(state) == "next"


def test_controller_intake_preserves_ordinary_archive_at_state_limit(monkeypatch):
    """Scan recorded controller events after space returns while ordinary capture drains."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    monkeypatch.setattr(capture, "_CONTROLLER_STATE_BUDGET", 1)
    client = Mock()
    client.request.return_value = {
        "items": [controller_rejection_event()],
        "metadata": {"continue": "next"},
    }
    page = targets.controller_failure_alerts(client, cursor="first")
    ordinary = batch_failure_alert()
    archived = []

    def upload(command, **_kwargs):
        archived.append(json.loads(Path(command[-1]).read_text())["labels"]["alertname"])
        return subprocess.CompletedProcess(
            command, 0, '{"s3_prefix":"s3://fixture/archived/"}'
        )

    monkeypatch.setattr(capture.subprocess, "run", upload)
    state = {}
    assert capture.capture_job_failure_alerts(
        {alert_series_key(ordinary): ordinary}, state, controller_events=page
    ) == (True, False)
    assert archived == ["IHVBatchJobFailed"]
    assert capture.controller_event_cursor(state) == "next"
    assert state[capture.STATE_KEY]["pending"] == {}


def test_oversize_controller_event_leaves_smaller_events_eligible(monkeypatch):
    """Skip a large candidate for this scan and preserve capacity for smaller events."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    monkeypatch.setattr(capture, "_CONTROLLER_STATE_BUDGET", 1500)
    client = Mock()
    client.request.return_value = {
        "items": [
            {**controller_rejection_event("event-large"), "message": "x" * 3000},
            controller_rejection_event("event-small"),
        ],
        "metadata": {"continue": "next"},
    }
    page = targets.controller_failure_alerts(client, cursor="first")
    uploaded = []

    def upload(command, **_kwargs):
        uploaded.append(json.loads(Path(command[-1]).read_text())["labels"]["event_uid"])
        return subprocess.CompletedProcess(
            command, 0, '{"s3_prefix":"s3://fixture/archived/"}'
        )

    monkeypatch.setattr(capture.subprocess, "run", upload)
    state = {}
    assert capture.capture_job_failure_alerts({}, state, controller_events=page) == (
        True,
        False,
    )
    assert uploaded == ["event-small"]
    assert capture.capture_job_failure_alerts({}, state, controller_events=page) == (
        True,
        False,
    )
    assert capture.controller_event_cursor(state) == "next"
    assert uploaded == ["event-small"]


def test_capture_retries_failed_upload_even_after_alert_notification(monkeypatch):
    """Keep capture retry state independent of the existing notification state."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    run = Mock(
        side_effect=[
            subprocess.CalledProcessError(1, ["capture"]),
            subprocess.CompletedProcess([], 0, '{"s3_prefix":"s3://test/ok/"}'),
        ]
    )
    monkeypatch.setattr(capture.subprocess, "run", run)
    current = {("ihv-cenic", "failure"): batch_failure_alert()}
    state = {"resources": {"already_notified": {"status": "failing"}}}
    assert capture.capture_job_failure_alerts(current, state) == (True, True)
    assert capture.capture_job_failure_alerts(current, state) == (True, False)
    assert capture.capture_job_failure_alerts(current, state) == (False, False)
    assert run.call_count == 2
    assert (
        current["ihv-cenic", "failure"]["diagnostic_capture"]["s3_prefix"] == "s3://test/ok/"
    )
    assert state["resources"]["already_notified"]["status"] == "failing"


def test_capture_runs_the_archive_module_as_a_real_child_process(monkeypatch):
    """Start the real archive child, so the module name of the process seam stays valid.

    Without S3 credentials the child stops at its configuration check, before any network
    read. The parent keeps the entry pending with the child's own safe error type and source.
    """
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("AWS_SECRET_ACCESS_KEY", raising=False)
    state: dict[str, object] = {}

    assert capture.capture_job_failure_alerts(
        {("ihv-cenic", "failure"): batch_failure_alert()}, state
    ) == (True, True)
    (entry,) = state[capture.STATE_KEY]["pending"].values()
    assert entry["last_error"] == {"error_type": "SystemExit", "source": "configuration"}


def test_confirmed_capture_survives_metric_gap_and_legacy_receipt(monkeypatch):
    """Keep the original capture for one UID and capture a replacement UID separately."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    run = Mock(
        return_value=subprocess.CompletedProcess([], 0, '{"s3_prefix":"s3://test/new/"}')
    )
    monkeypatch.setattr(capture.subprocess, "run", run)
    candidate = batch_failure_alert()
    candidate["labels"]["job_uid"] = "uid-a"
    identity = alert_series_key(candidate)
    saved_key = json.dumps([*identity, candidate["activeAt"]])
    original = {"s3_prefix": "s3://test/original/"}
    state = {
        capture.STATE_KEY: {
            "captured": {saved_key: original},
            "pending": {},
        }
    }

    capture.capture_job_failure_alerts({}, state)
    state = json.loads(json.dumps(state))
    assert state[capture.STATE_KEY]["captured"] == {saved_key: original}
    candidate["activeAt"] = "2026-11-18T17:00:00Z"
    capture.capture_job_failure_alerts({identity: candidate}, state)
    assert candidate["diagnostic_capture"] == original
    run.assert_not_called()

    replacement = batch_failure_alert()
    replacement["labels"]["job_uid"] = "uid-b"
    capture.capture_job_failure_alerts({alert_series_key(replacement): replacement}, state)
    assert replacement["diagnostic_capture"] == {"s3_prefix": "s3://test/new/"}
    run.assert_called_once()


def test_confirmed_capture_retry_keeps_one_pending_entry_for_a_changed_activation(monkeypatch):
    """A new activation time cannot queue a second capture during a durable retry."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    run = Mock(side_effect=subprocess.TimeoutExpired(["capture"], 45))
    monkeypatch.setattr(capture.subprocess, "run", run)
    candidate = batch_failure_alert()
    candidate["labels"]["job_uid"] = "uid-a"
    identity = alert_series_key(candidate)
    legacy_key = json.dumps([*identity, candidate["activeAt"]])
    state = {
        capture.STATE_KEY: {
            "captured": {},
            "pending": {legacy_key: {"alert": candidate, "attempts": 3}},
            "cursor": legacy_key,
        }
    }
    reappeared = batch_failure_alert()
    reappeared["labels"]["job_uid"] = "uid-a"
    reappeared["activeAt"] = "2026-11-18T17:00:00Z"

    assert capture.capture_job_failure_alerts({identity: reappeared}, state) == (True, True)
    (pending,) = state[capture.STATE_KEY]["pending"].values()
    assert pending["attempts"] == 4
    assert pending["alert"]["activeAt"] == candidate["activeAt"]
    run.assert_called_once()


@pytest.mark.parametrize(
    ("native_uid", "status_code", "retained"),
    [
        ("uid-a", None, True),
        ("uid-b", None, False),
        ("", None, True),
        ("", 404, False),
        ("", 403, True),
        ("", 503, True),
        pytest.param("", "truncated", True, id="truncated-response"),
    ],
)
def test_inactive_terminal_receipt_uses_native_job_identity(
    monkeypatch, native_uid, status_code, retained
):
    """Remove a receipt only after Kubernetes confirms deletion or replacement."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    candidate = batch_failure_alert()
    candidate["labels"]["job_uid"] = "uid-a"
    identity = alert_series_key(candidate)
    saved_key = json.dumps([*identity, candidate["activeAt"]])
    receipt = {"s3_prefix": "s3://test/original/"}
    state = {capture.STATE_KEY: {"captured": {saved_key: receipt}, "pending": {}}}
    namespace, name = targets.failure_target(candidate)
    path = f"/apis/batch/v1/namespaces/{namespace}/jobs/{name}"
    client = Mock()
    if status_code == "truncated":
        client.request.side_effect = IncompleteRead(b'{"metadata":')
    elif status_code:
        client.request.side_effect = KubernetesApiError("GET", path, status_code, "test")
    else:
        client.request.return_value = {
            "metadata": {"namespace": namespace, "name": name, "uid": native_uid}
        }
    monkeypatch.setattr(
        capture.KubernetesServiceAccountClient, "from_environment", Mock(return_value=client)
    )
    collect = Mock()
    monkeypatch.setattr(capture.subprocess, "run", collect)

    capture.capture_job_failure_alerts({}, state)

    assert state[capture.STATE_KEY]["captured"] == ({saved_key: receipt} if retained else {})
    assert client.request.call_count == 1
    assert client.request.call_args.args == (path,)
    collect.assert_not_called()


def test_inactive_terminal_receipt_checks_rotate_across_polls(monkeypatch):
    """Do not let retained live Jobs prevent a later absent Job from being checked."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    captured = {}
    for index in range(9):
        candidate = batch_failure_alert()
        candidate["labels"]["job_uid"] = f"uid-{index}"
        candidate["labels"]["job_name"] += f"-{index}"
        key = json.dumps([*alert_series_key(candidate), candidate["activeAt"]])
        captured[key] = {"s3_prefix": "s3://test/original/"}
    state = {capture.STATE_KEY: {"captured": captured, "pending": {}}}

    def lookup(path, **_kwargs):
        name = path.rsplit("/", 1)[-1]
        index = name.rsplit("-", 1)[-1]
        if index == "8":
            raise KubernetesApiError("GET", path, 404, "test")
        return {"metadata": {"name": name, "namespace": "ihv-cenic", "uid": f"uid-{index}"}}

    client = Mock()
    client.request.side_effect = lookup
    monkeypatch.setattr(
        capture.KubernetesServiceAccountClient, "from_environment", Mock(return_value=client)
    )
    for _ in range(3):
        calls_before = client.request.call_count
        capture.capture_job_failure_alerts({}, state)
        assert 0 < client.request.call_count - calls_before <= 4
        state = json.loads(json.dumps(state))
    assert state[capture.STATE_KEY]["captured"] == {
        key: receipt for key, receipt in captured.items() if "uid-8" not in key
    }


def test_finished_capture_is_persisted_before_the_next_collector_starts(monkeypatch):
    """A crash in the second capture keeps the first UID's saved receipt."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    run = Mock(
        side_effect=[
            subprocess.CompletedProcess([], 0, '{"s3_prefix":"s3://test/first/"}'),
            KeyboardInterrupt(),
        ]
    )
    monkeypatch.setattr(capture.subprocess, "run", run)
    candidate = batch_failure_alert()
    candidate["labels"]["job_uid"] = "uid-a"
    second = batch_failure_alert()
    second["labels"]["job_uid"] = "uid-b"
    current = {alert_series_key(item): item for item in (candidate, second)}
    saved = []

    def persist(state):
        saved.append(json.loads(json.dumps(state)))

    with pytest.raises(KeyboardInterrupt):
        capture.capture_job_failure_alerts(current, {}, persist=persist)

    run.reset_mock(side_effect=True)
    run.return_value = subprocess.CompletedProcess([], 0, '{"s3_prefix":"s3://test/second/"}')
    capture.capture_job_failure_alerts(current, saved[-1], persist=persist)
    assert candidate["diagnostic_capture"] == {"s3_prefix": "s3://test/first/"}
    assert second["diagnostic_capture"] == {"s3_prefix": "s3://test/second/"}
    run.assert_called_once()


@pytest.mark.parametrize(
    ("stderr", "stage"),
    [
        (
            b"Capture stage: workload_read\nCapture stage: artifact_upload\n"
            b"Capture stage: synthetic-credential\npartial output",
            "artifact_upload",
        ),
        (b"Capture stage: synthetic-credential\n\xff", None),
        (None, None),
    ],
)
def test_capture_timeout_keeps_only_the_last_known_stage(monkeypatch, capsys, stderr, stage):
    """Keep a useful retry detail without storing arbitrary child output."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    run = Mock(side_effect=subprocess.TimeoutExpired(["capture"], 45, stderr=stderr))
    monkeypatch.setattr(capture.subprocess, "run", run)
    state = {}

    assert capture.capture_job_failure_alerts(
        {("ihv-cenic", "failure"): batch_failure_alert()}, state
    ) == (
        True,
        True,
    )

    (pending,) = state[capture.STATE_KEY]["pending"].values()
    detail = {"error_type": "TimeoutExpired"}
    if stage is not None:
        detail["stage"] = stage
    assert pending["last_error"] == detail
    assert (
        json.loads(capsys.readouterr().err.removeprefix("Batch diagnostic capture failed: "))
        == detail
    )
    assert run.call_args.kwargs["timeout"] == 45


def test_capture_disabled_leaves_delivery_state_and_api_untouched(monkeypatch):
    """Preserve existing bridge behavior until capture is explicitly enabled."""
    monkeypatch.delenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", raising=False)
    run = Mock()
    monkeypatch.setattr(capture.subprocess, "run", run)
    state = {}
    assert capture.capture_job_failure_alerts(
        {("ihv-cenic", "failure"): batch_failure_alert()}, state
    ) == (
        False,
        False,
    )
    assert state == {}
    run.assert_not_called()


def test_capture_queue_survives_alert_expiry_and_does_not_starve_later_jobs(monkeypatch):
    """Retry durable pending work fairly even after the Prometheus window expires."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    attempted = []

    def run(command, **kwargs):
        from pathlib import Path

        candidate = json.loads(Path(command[-1]).read_text())
        name = candidate["labels"]["job_name"]
        attempted.append(name)
        if name.endswith(("a", "b")):
            raise subprocess.CalledProcessError(
                1, command, stderr='{"source":"object_store","status_code":503}'
            )
        return subprocess.CompletedProcess(command, 0, '{"s3_prefix":"s3://test/ok/"}')

    monkeypatch.setattr(capture.subprocess, "run", run)
    current = {}
    for suffix in ["a", "b", "c"]:
        candidate = batch_failure_alert()
        candidate["labels"]["job_name"] = "video-splat-" + suffix
        current["ihv-cenic", suffix] = candidate
    state = {}
    assert capture.capture_job_failure_alerts(current, state) == (True, True)
    assert len(state[capture.STATE_KEY]["pending"]) == 3
    # No firing alert remains, but pending work must still advance to c and retry a.
    assert capture.capture_job_failure_alerts({}, state) == (True, True)
    assert attempted == ["video-splat-a", "video-splat-b", "video-splat-c", "video-splat-a"]
    assert len(state[capture.STATE_KEY]["pending"]) == 2
    assert all(
        e["last_error"]["status_code"] == 503
        for e in state[capture.STATE_KEY]["pending"].values()
    )


def test_pending_capture_resumes_archive_scan_after_timeout(monkeypatch):
    """Keep the last checked folder when a later read exceeds the helper deadline."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    candidate = batch_failure_alert()
    candidate["labels"]["job_uid"] = "uid-a"
    cursor = "_logs/job/ihv-cenic/video-splat-recovery-test/20261117T170010Z/"
    run = Mock(
        side_effect=[
            subprocess.TimeoutExpired(
                ["capture"], 45, stderr=f"Capture archive cursor: {cursor}\n".encode()
            ),
            subprocess.CompletedProcess([], 0, '{"s3_prefix":"s3://test/original/"}'),
        ]
    )
    monkeypatch.setattr(capture.subprocess, "run", run)
    state = {}
    current = {alert_series_key(candidate): candidate}

    assert capture.capture_job_failure_alerts(current, state) == (True, True)
    (pending,) = state[capture.STATE_KEY]["pending"].values()
    assert pending["archive_after"] == cursor
    assert capture.capture_job_failure_alerts(current, state) == (True, False)
    assert run.call_args.args[0][-2:] == ["--archive-after", cursor]
    assert state[capture.STATE_KEY]["pending"] == {}


def test_pending_capture_is_saved_before_a_collector_can_be_killed(monkeypatch):
    """Restart from durable pending work after collector loss and alert expiry."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    saved = []

    def persist(state):
        saved.append(json.loads(json.dumps(state)))

    monkeypatch.setattr(capture.subprocess, "run", Mock(side_effect=KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        capture.capture_job_failure_alerts(
            {("ihv-cenic", "failure"): batch_failure_alert()}, {}, persist=persist
        )
    assert len(saved[-1][capture.STATE_KEY]["pending"]) == 1
    restarted = saved[-1]
    run = Mock(
        return_value=subprocess.CompletedProcess([], 0, '{"s3_prefix":"s3://test/recovered/"}')
    )
    monkeypatch.setattr(capture.subprocess, "run", run)
    assert capture.capture_job_failure_alerts({}, restarted, persist=persist) == (True, False)
    assert not saved[-1][capture.STATE_KEY]["pending"]
    run.assert_called_once()
