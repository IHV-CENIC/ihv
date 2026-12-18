"""Verify the one-alert archive helper that the capture queue runs as a child process."""

import json
from unittest.mock import Mock

import pytest

from k8s.monitoring import prometheus_failure_archive as archive
from k8s.monitoring import prometheus_failure_targets as targets
from k8s.runtime.k8s_service_account import KubernetesApiError
from tests.support.prometheus_alert_test_support import (
    batch_failure_alert,
    controller_rejection_event,
)


def _job(uid: str, created: str = "2026-11-17T16:50:00Z") -> dict:
    """Return the Job of the batch failure alert, as the API serves it."""
    return {
        "metadata": {
            "namespace": "ihv-cenic",
            "name": "video-splat-recovery-test",
            "uid": uid,
            "creationTimestamp": created,
        },
        "status": {"failed": 1},
    }


def test_controller_archive_uses_stable_prefix_after_native_event_disappears(monkeypatch):
    """Use the existing archive owner without needing the Job or Event to remain live."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "fixture")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "fixture")
    client = Mock()
    client.request.return_value = {"items": [controller_rejection_event()]}
    (event,) = targets.controller_failure_alerts(client).alerts.values()
    monkeypatch.setattr(
        archive.KubernetesServiceAccountClient,
        "from_environment",
        Mock(side_effect=AssertionError),
    )
    put = {}

    def directory(_uploader, path, prefix):
        assert (
            json.loads((path / "controller-event.json").read_text())
            == controller_rejection_event()
        )
        assert prefix.endswith("/colmap-sfm-test/controller-event-event-a")
        put["event"] = prefix

    def complete(_uploader, path, key):
        assert put["event"] == key.removesuffix("/capture-complete.json")
        put[key] = path.read_text()

    monkeypatch.setattr(archive.S3Uploader, "read_object", lambda self, key, **_: put.get(key))
    upload = Mock(side_effect=directory)
    monkeypatch.setattr(archive.S3Uploader, "upload_directory", lambda *args: upload(*args))
    monkeypatch.setattr(archive.S3Uploader, "upload_file", complete)
    result = archive.archive_alert(event)
    assert result == archive.archive_alert(event)
    upload.assert_called_once()


@pytest.mark.parametrize("missing", [False, True])
@pytest.mark.parametrize("uid", ["uid-a", "uid-b"])
def test_shared_capture_retains_missing_outcome_and_publishes_marker_last(
    monkeypatch, capsys, missing, uid
):
    """Reuse native capture and S3 transport while preserving deletion uncertainty."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic")
    client = Mock()
    client.request.return_value = {"metadata": {}, "items": []}
    monkeypatch.setattr(
        archive.KubernetesServiceAccountClient, "from_environment", lambda: client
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
        (root / "job.json").write_text(json.dumps(_job("uid-a")))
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

    monkeypatch.setattr(archive, "capture_workload_bundle", native)
    monkeypatch.setattr(archive.S3Uploader, "list_prefixes", lambda *_, **__: ())
    monkeypatch.setattr(archive.S3Uploader, "upload_directory", upload_directory)
    monkeypatch.setattr(archive.S3Uploader, "upload_file", upload_file)
    candidate = batch_failure_alert()
    candidate["labels"]["job_uid"] = uid
    result = archive.archive_alert(candidate)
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
    # A captured Job reads the namespace events. A missing Job reads its own events by UID.
    queries = (
        [{"fieldSelector": f"involvedObject.kind=Job,involvedObject.uid={uid}"}]
        if unavailable
        else [{"limit": "100"}]
    )
    assert [call.kwargs["query"] for call in client.request.call_args_list] == queries


def test_alert_capture_keeps_the_events_of_a_deleted_pod(monkeypatch):
    """Keep the events of a Pod that NRP deleted, which only its generated name identifies."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic")

    def event(kind, name, uid, created="2026-11-17T16:55:00Z"):
        return {
            "metadata": {"creationTimestamp": created},
            "involvedObject": {"kind": kind, "name": name, "uid": uid},
        }

    deleted = event("Pod", "video-splat-recovery-test-ab12c", "pod-gone")
    earlier = event("Pod", "video-splat-recovery-test-zz999", "old", "2026-11-17T16:00:00Z")
    other = event("Pod", "another-job-ab12c", "other")
    client = Mock()
    client.request.return_value = {"metadata": {}, "items": [deleted, earlier, other]}
    monkeypatch.setattr(
        archive.KubernetesServiceAccountClient, "from_environment", lambda: client
    )

    def native(client, root, namespace, **kwargs):
        (root / "job.json").write_text(json.dumps(_job("uid-a")))
        (root / "pods.json").write_text('{"items": []}')
        return True

    written = {}

    def upload_directory(self, directory, prefix):
        written["events"] = json.loads((directory / "events.json").read_text())

    monkeypatch.setattr(archive, "capture_workload_bundle", native)
    monkeypatch.setattr(archive.S3Uploader, "list_prefixes", lambda *_, **__: ())
    monkeypatch.setattr(archive.S3Uploader, "upload_directory", upload_directory)
    monkeypatch.setattr(archive.S3Uploader, "upload_file", Mock())
    candidate = batch_failure_alert()
    candidate["labels"]["job_uid"] = "uid-a"

    assert archive.archive_alert(candidate)["status"] == "resources_captured"
    assert written["events"] == [deleted]


@pytest.mark.parametrize("alertname", ["IHVBatchJobFailed", "IHVBatchJobDisappeared"])
@pytest.mark.parametrize("uid", [None, "invalid uid", 123, True])
def test_name_only_archive_keeps_unknown_outcome_without_native_reads(
    monkeypatch, alertname, uid
):
    """Keep the original alert without inspecting a Job whose name may have been reused."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic")
    native = Mock(side_effect=AssertionError("No Job UID means no Kubernetes access"))
    monkeypatch.setattr(archive.KubernetesServiceAccountClient, "from_environment", native)
    archive_lookup = Mock(side_effect=AssertionError("No Job UID means no receipt lookup"))
    monkeypatch.setattr(archive, "_completed_capture", archive_lookup)
    files = []

    def upload_directory(self, directory, prefix):
        assert json.loads((directory / "alert.json").read_text()) == candidate
        files.extend(path.name for path in directory.iterdir())

    def upload_file(self, path, key):
        assert json.loads(path.read_text())["status"] == "resource_missing_outcome_unknown"
        files.append(path.name)

    monkeypatch.setattr(archive.S3Uploader, "upload_directory", upload_directory)
    monkeypatch.setattr(archive.S3Uploader, "upload_file", upload_file)
    candidate = batch_failure_alert()
    candidate["labels"]["alertname"] = alertname
    if uid is not None:
        candidate["labels"]["job_uid"] = uid

    assert archive.archive_alert(candidate)["status"] == "resource_missing_outcome_unknown"
    native.assert_not_called()
    archive_lookup.assert_not_called()
    assert files == ["alert.json", "capture-complete.json"]


@pytest.mark.parametrize("outcome", ["matched", "replaced", "missing"])
def test_no_pod_archive_keeps_only_the_observed_job(monkeypatch, outcome):
    """A delayed warning cannot capture a same-name replacement Job."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic")
    candidate = batch_failure_alert()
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
        assert kwargs["query"] == {"limit": "100"}
        return {"metadata": {}, "items": [event]}

    def upload_directory(self, directory, prefix):
        assert json.loads((directory / "alert.json").read_text()) == candidate
        if outcome == "matched":
            # The capture and the sweeper write job.json in this format too.
            assert (directory / "job.json").read_text() == (
                json.dumps(job, indent=2, sort_keys=True) + "\n"
            )
            assert json.loads((directory / "events.json").read_text()) == [event]
        else:
            assert sorted(item.name for item in directory.iterdir()) == ["alert.json"]

    client.request.side_effect = request
    monkeypatch.setattr(
        archive.KubernetesServiceAccountClient, "from_environment", lambda: client
    )
    monkeypatch.setattr(archive.S3Uploader, "upload_directory", upload_directory)
    monkeypatch.setattr(archive.S3Uploader, "upload_file", Mock())

    assert archive.archive_alert(candidate)["status"] == (
        "resources_captured" if outcome == "matched" else "resource_missing_outcome_unknown"
    )
    assert client.request.call_count == (2 if outcome == "matched" else 1)


def test_capture_helper_reports_safe_api_error_details(monkeypatch, tmp_path, capsys):
    """Retain the API status while excluding arbitrary response text and credentials."""
    path = tmp_path / "alert.json"
    path.write_text(json.dumps(batch_failure_alert()))
    monkeypatch.setattr("sys.argv", ["capture", "--alert-file", str(path)])
    monkeypatch.setattr(
        archive,
        "archive_alert",
        Mock(
            side_effect=KubernetesApiError(
                "GET", "/sensitive-path", 403, "synthetic-credential-must-not-appear"
            )
        ),
    )
    assert archive.main() == 1
    error = capsys.readouterr().err
    assert json.loads(error) == {
        "error_type": "KubernetesApiError",
        "source": "kubernetes",
        "status_code": 403,
    }
    assert "synthetic-credential" not in error


def test_missing_local_receipt_reuses_completed_archive_for_same_job_uid(monkeypatch):
    """Recover an archived receipt after the CronJob loses its local copy."""
    candidate = batch_failure_alert()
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
    monkeypatch.setattr(archive, "S3Uploader", Mock(return_value=store))
    monkeypatch.setenv("LOG_S3_BUCKET", "ihv-cenic")
    monkeypatch.setenv("LOG_S3_PREFIX", "_logs")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    native = Mock(side_effect=AssertionError("An archived capture needs no native read"))
    monkeypatch.setattr(archive.KubernetesServiceAccountClient, "from_environment", native)

    assert archive.archive_alert(candidate) == receipt(original)
    store.list_prefixes.assert_called_once_with(prefix, after=None)
    store.upload_file.assert_not_called()
    store.upload_directory.assert_not_called()
