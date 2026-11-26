"""Verify durable diagnostics independently of worker death and notification state."""

from http.client import IncompleteRead
import json
from pathlib import Path
import subprocess
from unittest.mock import Mock

import pytest

from k8s.monitoring import prometheus_failure_capture as capture
from k8s.monitoring.prometheus_alert_contract import alert_series_key
from k8s.runtime.k8s_service_account import KubernetesApiError


def alert():
    """Return one owned terminal failure with a stable observation identity."""
    return {
        "labels": {
            "alertname": "IHVBatchJobFailed",
            "namespace": "ihv-cenic",
            "team": "ihv",
            "job_name": "video-splat-recovery-test",
        },
        "activeAt": "2026-11-17T17:00:00Z",
    }


def controller_event(event_uid="event-a", job_uid="job-a"):
    """Return a native Job controller rejection."""
    return {
        "metadata": {
            "uid": event_uid,
            "namespace": "ihv-cenic",
            "creationTimestamp": "2026-11-26T14:50:00Z",
        },
        "involvedObject": {
            "kind": "Job",
            "name": "colmap-sfm-test",
            "namespace": "ihv-cenic",
            "uid": job_uid,
        },
        "reason": "FailedCreate",
        "reportingComponent": "job-controller",
        "message": "Quota rejected the Pod.",
    }


def test_controller_rejections_keep_exact_event_identity():
    """Select only Splat Job controller failures and keep replacement identities separate."""
    first = controller_event()
    updated = {**first, "count": 2, "lastTimestamp": "2026-11-26T14:51:00Z"}
    second = controller_event("event-b", "job-b")
    client = Mock()
    client.request.return_value = {
        "items": [
            first,
            second,
            {**first, "reason": "SuccessfulCreate"},
            {**first, "reportingComponent": "other"},
            {**first, "involvedObject": {**first["involvedObject"], "name": "other"}},
        ]
    }
    found = capture.controller_failure_alerts(client).alerts
    assert len(found) == 2
    client.request.assert_called_once_with(
        "/api/v1/namespaces/ihv-cenic/events",
        query={"fieldSelector": "involvedObject.kind=Job,reason=FailedCreate", "limit": "64"},
        timeout=5,
    )
    client.request.return_value = {"items": [updated]}
    (identity,) = capture.controller_failure_alerts(client).alerts
    assert identity in found
    assert found[identity]["native_event"] == first


def test_controller_event_retries_after_event_expiry_and_keeps_receipt_on_read_error(
    monkeypatch,
):
    """Save the event before an upload and retry its copy after Kubernetes drops it."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    client = Mock()
    client.request.return_value = {"items": [controller_event()]}
    events = capture.controller_failure_alerts(client)
    saved = []
    receipt = '{"s3_prefix":"s3://fixture/archived/"}'

    def run(command, **_kwargs):
        assert saved[-1][capture.STATE_KEY]["pending"]
        (retried,) = saved[-1][capture.STATE_KEY]["pending"].values()
        assert retried["alert"]["native_event"] == controller_event()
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
        {}, state, controller_events=capture.ControllerEventPage({}), persist=persist
    ) == (True, False)
    assert state[capture.STATE_KEY]["captured"] == {}
    assert run.call_count == 2


def test_controller_archive_uses_stable_prefix_after_native_event_disappears(monkeypatch):
    """Use the existing archive owner without needing the Job or Event to remain live."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "fixture")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "fixture")
    client = Mock()
    client.request.return_value = {"items": [controller_event()]}
    (event,) = capture.controller_failure_alerts(client).alerts.values()
    monkeypatch.setattr(
        capture.KubernetesServiceAccountClient,
        "from_environment",
        Mock(side_effect=AssertionError),
    )
    put = {}

    def directory(_uploader, path, prefix):
        assert json.loads((path / "controller-event.json").read_text()) == controller_event()
        assert prefix.endswith("/colmap-sfm-test/controller-event-event-a")
        put["event"] = prefix

    def complete(_uploader, path, key):
        assert put["event"] == key.removesuffix("/capture-complete.json")
        put[key] = path.read_text()

    monkeypatch.setattr(capture.S3Uploader, "read_object", lambda self, key, **_: put.get(key))
    upload = Mock(side_effect=directory)
    monkeypatch.setattr(capture.S3Uploader, "upload_directory", lambda *args: upload(*args))
    monkeypatch.setattr(capture.S3Uploader, "upload_file", complete)
    result = capture.archive_alert(event)
    assert result == capture.archive_alert(event)
    upload.assert_called_once()


def test_controller_pages_resume_after_backlog_drains(monkeypatch):
    """Process deferred observations in a page before advancing its cursor."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    monkeypatch.setattr(capture, "_CONTROLLER_PENDING_LIMIT", 1)
    monkeypatch.setattr(capture, "_CONTROLLER_RECEIPT_LIMIT", 2)
    client = Mock()
    client.request.return_value = {
        "items": [controller_event("event-a"), controller_event("event-b")],
        "metadata": {"continue": "next"},
    }
    page = capture.controller_failure_alerts(client, cursor="first")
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
        "items": [controller_event()],
        "metadata": {"continue": "next"},
    }
    page = capture.controller_failure_alerts(client, cursor="first")
    ordinary = alert()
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
            {**controller_event("event-large"), "message": "x" * 3000},
            controller_event("event-small"),
        ],
        "metadata": {"continue": "next"},
    }
    page = capture.controller_failure_alerts(client, cursor="first")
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


def test_controller_list_restarts_an_expired_page():
    """Restart once from a replacement native snapshot when a cursor expires."""
    client = Mock()
    client.request.side_effect = [
        KubernetesApiError("GET", "/events", 410, "expired"),
        {"items": [controller_event()]},
    ]
    page = capture.controller_failure_alerts(client, cursor="expired")
    assert page.cursor == "" and page.following == "" and len(page.alerts) == 1
    first, second = client.request.call_args_list
    assert first.kwargs["query"]["continue"] == "expired"
    assert "continue" not in second.kwargs["query"]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("namespace", "other"),
        ("team", "other"),
        ("job_name", "../../secrets"),
        ("job_name", "another-job"),
        ("alertname", "IHVWorkloadMemoryWarning"),
    ],
)
def test_capture_rejects_unowned_targets(key, value):
    """Do not let alert labels authorize arbitrary Kubernetes reads."""
    candidate = alert()
    candidate["labels"][key] = value
    assert capture.failure_target(candidate) is None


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
    current = {("ihv-cenic", "failure"): alert()}
    state = {"resources": {"already_notified": {"status": "failing"}}}
    assert capture.capture_job_failure_alerts(current, state) == (True, True)
    assert capture.capture_job_failure_alerts(current, state) == (True, False)
    assert capture.capture_job_failure_alerts(current, state) == (False, False)
    assert run.call_count == 2
    assert (
        current["ihv-cenic", "failure"]["diagnostic_capture"]["s3_prefix"] == "s3://test/ok/"
    )
    assert state["resources"]["already_notified"]["status"] == "failing"


def test_confirmed_capture_survives_metric_gap_and_legacy_receipt(monkeypatch):
    """Keep the original capture for one UID and capture a replacement UID separately."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    run = Mock(
        return_value=subprocess.CompletedProcess([], 0, '{"s3_prefix":"s3://test/new/"}')
    )
    monkeypatch.setattr(capture.subprocess, "run", run)
    candidate = alert()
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

    replacement = alert()
    replacement["labels"]["job_uid"] = "uid-b"
    capture.capture_job_failure_alerts({alert_series_key(replacement): replacement}, state)
    assert replacement["diagnostic_capture"] == {"s3_prefix": "s3://test/new/"}
    run.assert_called_once()


def test_confirmed_capture_retry_keeps_one_pending_entry_for_a_changed_activation(monkeypatch):
    """A new activation time cannot queue a second capture during a durable retry."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    run = Mock(side_effect=subprocess.TimeoutExpired(["capture"], 45))
    monkeypatch.setattr(capture.subprocess, "run", run)
    candidate = alert()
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
    reappeared = alert()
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
    candidate = alert()
    candidate["labels"]["job_uid"] = "uid-a"
    identity = alert_series_key(candidate)
    saved_key = json.dumps([*identity, candidate["activeAt"]])
    receipt = {"s3_prefix": "s3://test/original/"}
    state = {capture.STATE_KEY: {"captured": {saved_key: receipt}, "pending": {}}}
    namespace, name = capture.failure_target(candidate)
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
        candidate = alert()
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
    candidate = alert()
    candidate["labels"]["job_uid"] = "uid-a"
    second = alert()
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

    assert capture.capture_job_failure_alerts({("ihv-cenic", "failure"): alert()}, state) == (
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


@pytest.mark.parametrize("missing", [False, True])
@pytest.mark.parametrize("uid", ["uid-a", "uid-b"])
def test_shared_capture_retains_missing_outcome_and_publishes_marker_last(
    monkeypatch, capsys, missing, uid
):
    """Reuse native capture and S3 transport while preserving deletion uncertainty."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic")
    client = Mock()
    client.request.return_value = {"items": []}
    monkeypatch.setattr(
        capture.KubernetesServiceAccountClient, "from_environment", lambda: client
    )
    calls = []

    def native(client, root, namespace, **kwargs):
        assert namespace == "ihv-cenic"
        assert kwargs["resource_name"] == "video-splat-recovery-test"
        assert kwargs["expected_job_uid"] == uid
        if missing:
            raise KubernetesApiError("GET", "/job", 404, "gone")
        if uid == "uid-b":
            return False
        (root / "job.json").write_text('{"metadata":{"uid":"uid-a"},"status":{"failed":1}}')
        (root / "pods.json").write_text(
            '{"items":[{"metadata":{"name":"pod-a","uid":"pod-uid-a"}}]}'
        )
        return True

    def upload_directory(self, directory, prefix):
        assert not (directory / "capture-complete.json").exists()
        assert json.loads((directory / "alert.json").read_text()) == candidate
        assert (directory / "job.json").exists() == (not missing and uid != "uid-b")
        calls.append("artifacts")

    def upload_file(self, path, key):
        assert path.name == "capture-complete.json"
        calls.append("complete")

    monkeypatch.setattr(capture, "capture_workload_bundle", native)
    monkeypatch.setattr(capture.S3Uploader, "list_prefixes", lambda *_, **__: ())
    monkeypatch.setattr(capture.S3Uploader, "upload_directory", upload_directory)
    monkeypatch.setattr(capture.S3Uploader, "upload_file", upload_file)
    candidate = alert()
    candidate["labels"]["job_uid"] = uid
    result = capture.archive_alert(candidate)
    unavailable = missing or uid == "uid-b"
    assert result["status"] == (
        "resource_missing_outcome_unknown" if unavailable else "resources_captured"
    )
    assert calls == ["artifacts", "complete"]
    assert capsys.readouterr().err.splitlines() == [
        "Capture stage: archive_lookup",
        "Capture stage: workload_read",
        "Capture stage: event_read",
        "Capture stage: artifact_upload",
        "Capture stage: completion_upload",
    ]
    selectors = [f"involvedObject.kind=Job,involvedObject.uid={uid}"] if unavailable else []
    if not unavailable:
        selectors = [
            "involvedObject.kind=Job,involvedObject.uid=uid-a",
            "involvedObject.kind=Pod,involvedObject.uid=pod-uid-a",
        ]
    assert [
        call.kwargs["query"]["fieldSelector"] for call in client.request.call_args_list
    ] == selectors


@pytest.mark.parametrize("alertname", ["IHVBatchJobFailed", "IHVBatchJobDisappeared"])
@pytest.mark.parametrize("uid", [None, "invalid uid", 123, True])
def test_name_only_archive_keeps_unknown_outcome_without_native_reads(
    monkeypatch, alertname, uid
):
    """Keep the original alert without inspecting a Job whose name may have been reused."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic")
    native = Mock(side_effect=AssertionError("No Job UID means no Kubernetes access"))
    monkeypatch.setattr(capture.KubernetesServiceAccountClient, "from_environment", native)
    archive_lookup = Mock(side_effect=AssertionError("No Job UID means no receipt lookup"))
    monkeypatch.setattr(capture, "_completed_capture", archive_lookup)
    files = []

    def upload_directory(self, directory, prefix):
        assert json.loads((directory / "alert.json").read_text()) == candidate
        files.extend(path.name for path in directory.iterdir())

    def upload_file(self, path, key):
        assert json.loads(path.read_text())["status"] == "resource_missing_outcome_unknown"
        files.append(path.name)

    monkeypatch.setattr(capture.S3Uploader, "upload_directory", upload_directory)
    monkeypatch.setattr(capture.S3Uploader, "upload_file", upload_file)
    candidate = alert()
    candidate["labels"]["alertname"] = alertname
    if uid is not None:
        candidate["labels"]["job_uid"] = uid

    assert capture.archive_alert(candidate)["status"] == "resource_missing_outcome_unknown"
    native.assert_not_called()
    archive_lookup.assert_not_called()
    assert files == ["alert.json", "capture-complete.json"]


@pytest.mark.parametrize("outcome", ["matched", "replaced", "missing"])
def test_no_pod_archive_keeps_only_the_observed_job(monkeypatch, outcome):
    """A delayed warning cannot capture a same-name replacement Job."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic")
    candidate = alert()
    candidate["labels"]["alertname"] = "IHVBatchJobNoPod"
    candidate["labels"]["job_created_unix"] = "1795108500"
    name = candidate["labels"]["job_name"]
    native_uid = "uid-a" if outcome == "matched" else "uid-b"
    created = "2026-11-19T17:15:00Z" if outcome == "matched" else "2026-11-19T17:22:00Z"
    job = {
        "metadata": {
            "namespace": "ihv-cenic",
            "name": name,
            "uid": native_uid,
            "creationTimestamp": created,
        }
    }
    event = {"reason": "FailedCreate", "involvedObject": {"uid": native_uid}}
    job_path = f"/apis/batch/v1/namespaces/ihv-cenic/jobs/{name}"
    event_path = "/api/v1/namespaces/ihv-cenic/events"
    client = Mock()

    def request(path, **kwargs):
        if path == job_path:
            if outcome == "missing":
                raise KubernetesApiError("GET", job_path, 404, "gone")
            return job
        assert path == event_path and outcome == "matched"
        assert kwargs["query"] == {
            "fieldSelector": "involvedObject.kind=Job,involvedObject.uid=uid-a"
        }
        return {"items": [event]}

    def upload_directory(self, directory, prefix):
        assert json.loads((directory / "alert.json").read_text()) == candidate
        if outcome == "matched":
            assert json.loads((directory / "job.json").read_text()) == job
            assert json.loads((directory / "events-0.json").read_text()) == {"items": [event]}
        else:
            assert sorted(item.name for item in directory.iterdir()) == ["alert.json"]

    client.request.side_effect = request
    monkeypatch.setattr(
        capture.KubernetesServiceAccountClient, "from_environment", lambda: client
    )
    monkeypatch.setattr(capture.S3Uploader, "upload_directory", upload_directory)
    monkeypatch.setattr(capture.S3Uploader, "upload_file", Mock())

    assert capture.archive_alert(candidate)["status"] == (
        "resources_captured" if outcome == "matched" else "resource_missing_outcome_unknown"
    )
    assert client.request.call_count == (2 if outcome == "matched" else 1)


def test_capture_disabled_leaves_delivery_state_and_api_untouched(monkeypatch):
    """Preserve existing bridge behavior until capture is explicitly enabled."""
    monkeypatch.delenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", raising=False)
    run = Mock()
    monkeypatch.setattr(capture.subprocess, "run", run)
    state = {}
    assert capture.capture_job_failure_alerts({("ihv-cenic", "failure"): alert()}, state) == (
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
        candidate = alert()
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


def test_capture_helper_reports_safe_api_error_details(monkeypatch, tmp_path, capsys):
    """Retain the API status while excluding arbitrary response text and credentials."""
    path = tmp_path / "alert.json"
    path.write_text(json.dumps(alert()))
    monkeypatch.setattr("sys.argv", ["capture", "--alert-file", str(path)])
    monkeypatch.setattr(
        capture,
        "archive_alert",
        Mock(
            side_effect=KubernetesApiError(
                "GET", "/sensitive-path", 403, "synthetic-credential-must-not-appear"
            )
        ),
    )
    assert capture.main() == 1
    error = capsys.readouterr().err
    assert json.loads(error) == {
        "error_type": "KubernetesApiError",
        "source": "kubernetes",
        "status_code": 403,
    }
    assert "synthetic-credential" not in error


def test_missing_local_receipt_reuses_completed_archive_for_same_job_uid(monkeypatch):
    """Recover an archived receipt after the CronJob loses its local copy."""
    candidate = alert()
    candidate["labels"]["job_uid"] = "uid-a"
    name = candidate["labels"]["job_name"]
    prefix = f"_logs/job/ihv-cenic/{name}/"
    original = prefix + "20261117T170040Z/"
    replacement = prefix + "20261117T170020Z/"
    incomplete = prefix + "20261117T170010Z/"
    malformed = prefix + "20261117T170030Z/"

    def receipt(folder):
        return {"s3_prefix": f"s3://ihv-cenic/{folder}", "status": "resources_captured"}

    def job(uid):
        return {
            "metadata": {"uid": uid, "name": name, "namespace": "ihv-cenic"},
            "status": {"conditions": [{"type": "Failed", "status": "True"}]},
        }

    archives = {
        original + "capture-complete.json": receipt(original),
        original + "job.json": job("uid-a"),
        replacement + "capture-complete.json": receipt(replacement),
        replacement + "job.json": job("uid-b"),
        malformed + "capture-complete.json": receipt(malformed),
        malformed + "job.json": None,
    }
    store = Mock(bucket="ihv-cenic")
    store.list_prefixes.return_value = [incomplete, replacement, malformed, original]
    store.read_object.side_effect = lambda key, **_: (
        json.dumps(archives[key]).encode() if key in archives else None
    )
    monkeypatch.setattr(capture, "S3Uploader", Mock(return_value=store))
    monkeypatch.setenv("LOG_S3_BUCKET", "ihv-cenic")
    monkeypatch.setenv("LOG_S3_PREFIX", "_logs")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    native = Mock(side_effect=AssertionError("An archived capture needs no native read"))
    monkeypatch.setattr(capture.KubernetesServiceAccountClient, "from_environment", native)

    assert capture.archive_alert(candidate) == receipt(original)
    store.list_prefixes.assert_called_once_with(prefix, after=None)
    store.upload_file.assert_not_called()
    store.upload_directory.assert_not_called()


def test_pending_capture_resumes_archive_scan_after_timeout(monkeypatch):
    """Keep the last checked folder when a later read exceeds the helper deadline."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    candidate = alert()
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
            {("ihv-cenic", "failure"): alert()}, {}, persist=persist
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
