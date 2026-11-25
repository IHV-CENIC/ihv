"""Verify durable diagnostics independently of worker death and notification state."""

import json
import subprocess
from unittest.mock import Mock

import pytest

from k8s.monitoring import prometheus_failure_capture as capture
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
@pytest.mark.parametrize("uid", [None, "uid-a", "uid-b"])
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
        if missing:
            raise KubernetesApiError("GET", "/job", 404, "gone")
        (root / "job.json").write_text('{"metadata":{"uid":"uid-a"},"status":{"failed":1}}')
        (root / "pods.json").write_text('{"items":[]}')

    def upload_directory(self, directory, prefix):
        assert not (directory / "capture-complete.json").exists()
        assert json.loads((directory / "alert.json").read_text()) == candidate
        calls.append("artifacts")

    def upload_file(self, path, key):
        assert path.name == "capture-complete.json"
        calls.append("complete")

    monkeypatch.setattr(capture, "capture_workload_bundle", native)
    monkeypatch.setattr(capture.S3Uploader, "upload_directory", upload_directory)
    monkeypatch.setattr(capture.S3Uploader, "upload_file", upload_file)
    candidate = alert()
    if uid is not None:
        candidate["labels"]["job_uid"] = uid
    if uid == "uid-b" and not missing:
        with pytest.raises(ValueError, match="UID"):
            capture.archive_alert(candidate)
        assert calls == []
        return
    result = capture.archive_alert(candidate)
    assert result["status"] == (
        "resource_missing_outcome_unknown" if missing else "resources_captured"
    )
    assert calls == ["artifacts", "complete"]
    assert capsys.readouterr().err.splitlines() == [
        "Capture stage: workload_read",
        "Capture stage: event_read",
        "Capture stage: artifact_upload",
        "Capture stage: completion_upload",
    ]
    assert client.request.call_args.kwargs["query"] == {
        "fieldSelector": "involvedObject.name=video-splat-recovery-test"
    }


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
