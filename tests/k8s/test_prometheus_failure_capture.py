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
    assert capture.capture_job_failure_alerts(current, state) == (False, True)
    assert capture.capture_job_failure_alerts(current, state) == (True, False)
    assert capture.capture_job_failure_alerts(current, state) == (False, False)
    assert run.call_count == 2
    assert (
        current["ihv-cenic", "failure"]["diagnostic_capture"]["s3_prefix"] == "s3://test/ok/"
    )
    assert state["resources"]["already_notified"]["status"] == "failing"


@pytest.mark.parametrize("missing", [False, True])
def test_shared_capture_retains_missing_outcome_and_publishes_marker_last(
    monkeypatch, missing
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
        (root / "job.json").write_text('{"status":{"failed":1}}')
        (root / "pods.json").write_text('{"items":[]}')

    def upload_directory(self, directory, prefix):
        assert not (directory / "capture-complete.json").exists()
        assert json.loads((directory / "alert.json").read_text()) == alert()
        calls.append("artifacts")

    def upload_file(self, path, key):
        assert path.name == "capture-complete.json"
        calls.append("complete")

    monkeypatch.setattr(capture, "capture_workload_bundle", native)
    monkeypatch.setattr(capture.S3Uploader, "upload_directory", upload_directory)
    monkeypatch.setattr(capture.S3Uploader, "upload_file", upload_file)
    result = capture.archive_alert(alert())
    assert result["status"] == (
        "resource_missing_outcome_unknown" if missing else "resources_captured"
    )
    assert calls == ["artifacts", "complete"]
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
