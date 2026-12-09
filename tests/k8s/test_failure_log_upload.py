"""Focused tests for direct failure-log upload, API, and artifact owners."""

from __future__ import annotations

from email.message import Message
import io
import json
import ssl
import sys
import urllib.error
import urllib.parse
from pathlib import Path
from types import SimpleNamespace

import pytest

from k8s.failure_logging import failure_log_upload
from k8s.failure_logging import failure_log_upload_settings
from k8s.failure_logging import k8s_failure_bundle_artifacts
from k8s.failure_logging import k8s_failure_capture
from k8s.runtime import k8s_service_account


def test_archive_object_size_rejection_does_not_abort_other_candidates(monkeypatch):
    """Reject oversized objects without treating an incomplete prefix listing as empty."""

    def open_request(request, *, timeout):
        size = 2 * 1024**2 + 1 if "list-type=2" in request.full_url else 64
        return io.BytesIO(b"x" * size)

    monkeypatch.setattr(
        failure_log_upload.urllib.request,
        "build_opener",
        lambda *_: SimpleNamespace(open=open_request),
    )
    store = failure_log_upload.S3Uploader("https://s3.example.test", "bucket", "key", "secret")

    assert store.read_object("folder/capture-complete.json", maximum=16) is None
    with pytest.raises(ValueError, match="exceeds the read limit"):
        list(store.list_prefixes("folder/"))


def test_archive_listing_signs_the_exact_prefix_and_cursor(monkeypatch):
    """Follow S3 pagination without dropping or changing the signed request scope."""
    responses = iter(
        [
            b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
            b"<IsTruncated>true</IsTruncated><NextContinuationToken>A+/=</NextContinuationToken>"
            b"<CommonPrefixes><Prefix>a/first/</Prefix></CommonPrefixes></ListBucketResult>",
            b"<ListBucketResult><IsTruncated>false</IsTruncated>"
            b"<CommonPrefixes><Prefix>a/second/</Prefix></CommonPrefixes></ListBucketResult>",
        ]
    )
    requests = []

    def read(request, maximum):
        requests.append(request)
        assert maximum == 2 * 1024**2
        return next(responses)

    monkeypatch.setattr(failure_log_upload.S3Uploader, "_read", staticmethod(read))
    store = failure_log_upload.S3Uploader("https://s3.example.test", "bucket", "key", "secret")

    assert list(store.list_prefixes("a/", after="a/previous/")) == ["a/first/", "a/second/"]
    first, second = requests
    assert (
        first.full_url
        == "https://s3.example.test/bucket?delimiter=%2F&list-type=2&prefix=a%2F&start-after=a%2Fprevious%2F"
    )
    assert second.full_url.removeprefix("https://s3.example.test/bucket?") == (
        "continuation-token=A%2B%2F%3D&delimiter=%2F&list-type=2&prefix=a%2F"
    )
    assert first.get_method() == second.get_method() == "GET"
    assert first.get_header("Authorization") != second.get_header("Authorization")


def test_rejected_put_reports_safe_request_identity_without_reading_body(
    tmp_path, monkeypatch, capsys, request
) -> None:
    """Report the response identity and preserve the exact HTTP error for callers."""
    path = tmp_path / "stderr.log"
    path.write_bytes(b"captured command failure")
    headers = Message()
    headers["x-amz-request-id"] = "tx-fixture-capacity-001"
    headers["Authorization"] = "private-header-value"
    failure = urllib.error.HTTPError(
        "https://private.example.test/do-not-log",
        507,
        "private response message",
        headers,
        io.BytesIO(b"private response body"),
    )
    request.addfinalizer(failure.close)
    calls = []

    def reject(request, *, timeout):
        calls.append((request, timeout))
        raise failure

    monkeypatch.setattr(failure_log_upload.urllib.request, "urlopen", reject)
    uploader = failure_log_upload.S3Uploader(
        "https://s3.example.test", "bucket", "fixture-access", "fixture-secret"
    )
    with pytest.raises(urllib.error.HTTPError) as caught:
        uploader.upload_file(path, "private-object-key")

    assert caught.value is failure
    assert failure.read() == b"private response body"
    assert len(calls) == 1 and calls[0][1] == 60
    assert calls[0][0].data == b"captured command failure"
    output = capsys.readouterr()
    assert output.err, "Rejected S3 PUT lacks response identity diagnostics"
    assert output.out == ""
    assert json.loads(output.err) == {
        "event": "failure_log_s3_upload_failed",
        "http_status": 507,
        "request_id": "tx-fixture-capacity-001",
    }


@pytest.mark.parametrize(
    "request_id",
    [None, "unsafe\nheader", "r" * 193, "tx-fixture-access-tail", "tx-fixture-secret-tail"],
)
def test_rejected_put_omits_invalid_or_credential_containing_request_ids(
    tmp_path, monkeypatch, capsys, request_id, request
) -> None:
    """Keep unsafe response headers and credential values out of diagnostics."""
    path = tmp_path / "stderr.log"
    path.write_bytes(b"failure")
    headers = Message()
    if request_id is not None:
        headers["x-amz-request-id"] = request_id
    failure = urllib.error.HTTPError(
        "https://s3.example.test/key", 507, "private message", headers, io.BytesIO(b"body")
    )

    request.addfinalizer(failure.close)

    def reject(request, *, timeout):
        raise failure

    monkeypatch.setattr(failure_log_upload.urllib.request, "urlopen", reject)
    uploader = failure_log_upload.S3Uploader(
        "https://s3.example.test", "bucket", "fixture-access", "fixture-secret"
    )
    with pytest.raises(urllib.error.HTTPError) as caught:
        uploader.upload_file(path, "key")
    assert caught.value is failure and failure.read() == b"body"
    output = capsys.readouterr().err
    assert output, "Rejected S3 PUT lacks response identity diagnostics"
    assert json.loads(output) == {
        "event": "failure_log_s3_upload_failed",
        "http_status": 507,
        "request_id": None,
    }


def test_failed_diagnostic_sink_preserves_original_upload_error(
    tmp_path, monkeypatch, request
) -> None:
    """A closed error stream must not replace the original S3 error."""
    path = tmp_path / "stderr.log"
    path.write_bytes(b"failure")
    failure = urllib.error.HTTPError(
        "https://s3.example.test/key", 507, "failure", Message(), io.BytesIO(b"body")
    )

    request.addfinalizer(failure.close)

    def reject(request, *, timeout):
        raise failure

    class ClosedStream:
        """Reject writes as a closed process error stream does."""

        def write(self, value):
            raise OSError("closed diagnostic stream")

        def flush(self):
            raise OSError("closed diagnostic stream")

    monkeypatch.setattr(failure_log_upload.urllib.request, "urlopen", reject)
    monkeypatch.setattr(sys, "stderr", ClosedStream())
    uploader = failure_log_upload.S3Uploader(
        "https://s3.example.test", "bucket", "fixture-access", "fixture-secret"
    )
    with pytest.raises(urllib.error.HTTPError) as caught:
        uploader.upload_file(path, "key")
    assert caught.value is failure and failure.read() == b"body"


def test_failure_log_upload_owners_expose_only_their_direct_contracts() -> None:
    """Keep configuration names off transport and transport names off settings."""

    assert not hasattr(failure_log_upload, "DEFAULT_ENDPOINT")
    assert not hasattr(failure_log_upload, "FailureLogUploadSettings")
    assert not hasattr(failure_log_upload, "slugify_path_component")
    assert not hasattr(failure_log_upload_settings, "S3Uploader")


def test_upload_settings_read_environment_and_build_slugged_prefix(monkeypatch) -> None:
    """Read S3 settings once and build the canonical failure-log object prefix."""

    monkeypatch.setenv("LOG_S3_BUCKET", "demo-bucket")
    monkeypatch.setenv("LOG_S3_PREFIX", "/demo-logs/")
    monkeypatch.setenv("LOG_S3_ENDPOINT_URL", "https://log-s3.example.test")
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://fallback-s3.example.test")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "demo-access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "demo-secret")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-west-2")

    settings = failure_log_upload_settings.FailureLogUploadSettings.from_environment()

    assert settings.bucket == "demo-bucket"
    assert settings.prefix == "/demo-logs/"
    assert settings.endpoint_url == "https://log-s3.example.test"
    assert settings.region == "us-west-2"
    assert (
        settings.object_prefix("job/run", "demo ns", "demo/name", "20260618T010203Z")
        == "demo-logs/job-run/demo-ns/demo-name/20260618T010203Z"
    )


def test_upload_settings_ignore_generic_s3_endpoint(monkeypatch) -> None:
    """Use the failure-log default when its dedicated endpoint is absent."""

    monkeypatch.delenv("LOG_S3_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://generic-s3.example.test")

    settings = failure_log_upload_settings.FailureLogUploadSettings.from_environment()

    assert settings.endpoint_url == failure_log_upload_settings.DEFAULT_ENDPOINT


def test_upload_settings_require_credentials(monkeypatch) -> None:
    """Raise the existing clear error when S3 credentials are missing."""

    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "demo-secret")
    settings = failure_log_upload_settings.FailureLogUploadSettings.from_environment()

    try:
        settings.require_credentials()
    except SystemExit as exc:
        assert str(exc) == "Missing AWS_ACCESS_KEY_ID or AWS_SECRET_ACCESS_KEY for S3 upload"
    else:
        raise AssertionError("missing access key should fail before upload")


def test_persistence_coordinator_builds_sigv4_transport_from_settings() -> None:
    """Keep settings-to-transport composition in the persistence coordinator."""

    asset_owner = Path("k8s/failure_logging/failure_logging_asset_paths.sh").read_text(
        encoding="utf-8"
    )
    transport_source = Path("k8s/failure_logging/failure_log_upload.py").read_text(
        encoding="utf-8"
    )
    persistence_source = Path("k8s/failure_logging/persist_k8s_failure_logs.py").read_text(
        encoding="utf-8"
    )

    assert (
        "from k8s.failure_logging.failure_log_upload_settings import" not in transport_source
    )
    assert "S3Uploader(" in persistence_source
    assert "endpoint_url=upload_settings.endpoint_url" in persistence_source
    assert "from common.values.time_helpers import utc_now_compact" in persistence_source
    assert "common/values/time_helpers.py" in asset_owner


def test_python_failure_log_consumers_import_direct_owners() -> None:
    """Prevent the removed mixed upload surface from returning through forwarding imports."""

    artifact_source = Path("k8s/failure_logging/k8s_failure_bundle_artifacts.py").read_text(
        encoding="utf-8"
    )
    capture_source = Path("k8s/failure_logging/k8s_failure_capture.py").read_text(
        encoding="utf-8"
    )
    client_source = Path("k8s/runtime/k8s_service_account.py").read_text(encoding="utf-8")
    persistence_source = Path("k8s/failure_logging/persist_k8s_failure_logs.py").read_text(
        encoding="utf-8"
    )

    assert k8s_failure_bundle_artifacts.__all__ == [
        "capture_pod_logs",
        "write_text",
    ]
    assert "KubernetesServiceAccountClient" in k8s_service_account.__all__
    for moved_name in (
        "KubernetesServiceAccountClient",
        "capture_pod_logs",
        "write_json",
        "write_text",
    ):
        assert not hasattr(k8s_failure_capture, moved_name)
    assert (
        "from k8s.failure_logging.failure_log_upload_settings import slugify_path_component"
        in (artifact_source)
    )
    assert "capture_pod_logs as _capture_pod_logs" in capture_source
    assert "from common.io.json_helpers import write_json as _write_json" in artifact_source
    assert "from common.io.json_helpers import write_json as _write_json" in capture_source
    assert "def write_json(" not in artifact_source
    assert "def capture_pod_logs(" not in capture_source
    assert "def write_json(" not in capture_source
    assert "def write_text(" not in capture_source
    assert "KubernetesServiceAccountClient as _KubernetesServiceAccountClient" in (
        capture_source
    )
    assert "write_text as _write_text" in persistence_source
    assert "from k8s.runtime.k8s_service_account import KubernetesServiceAccountClient" in (
        persistence_source
    )
    assert "urllib.request" not in artifact_source + capture_source + persistence_source
    assert "urllib.request" in client_source
    assert not Path("scripts/k8s_failure_capture_client.py").exists()
    assert (
        "from k8s.failure_logging.failure_log_upload import S3Uploader" in persistence_source
    )
    assert (
        "from k8s.failure_logging.failure_log_upload_settings import FailureLogUploadSettings"
        in (persistence_source)
    )
    assert k8s_failure_capture.__all__ == [
        "capture_pod_bundle",
        "capture_workload_bundle",
    ]
    for retired_name in (
        "capture_controller_bundle",
        "capture_job_bundle",
        "pod_names_from_list",
        "selector_from_match_labels",
    ):
        assert not hasattr(k8s_failure_capture, retired_name)
        assert retired_name not in persistence_source
    assert "capture_workload_bundle" in persistence_source
    assert ".uploader()" not in persistence_source
    assert ".from_settings(" not in persistence_source


@pytest.mark.parametrize(
    ("resource_type", "api_version", "related_path", "related_output", "selector"),
    [
        ("job", "batch/v1", None, None, "batch.kubernetes.io/controller-uid=demo-uid"),
        ("deployment", "apps/v1", "replicasets", "replicasets.json", "app=demo"),
        (
            "statefulset",
            "apps/v1",
            "controllerrevisions",
            "controllerrevisions.json",
            "app=demo",
        ),
    ],
)
def test_workload_capture_selects_exact_resource_dependents_and_pods(
    tmp_path,
    monkeypatch,
    resource_type,
    api_version,
    related_path,
    related_output,
    selector,
) -> None:
    """Share workload traversal without changing kind-specific API or artifact contracts."""

    workload_path = f"/apis/{api_version}/namespaces/demo-ns/{resource_type}s/demo"
    pods_path = "/api/v1/namespaces/demo-ns/pods"
    pod_path = f"{pods_path}/demo-0"
    workload_payload = {
        "kind": resource_type,
        "spec": {"selector": {"matchLabels": {"app": "demo"}}},
    }
    pod_payload = {"metadata": {"name": "demo-0"}, "spec": {"containers": []}}
    if resource_type == "job":
        workload_payload["metadata"] = {"uid": "demo-uid"}
        workload_payload["spec"]["selector"]["matchLabels"] = {
            "batch.kubernetes.io/controller-uid": "demo-uid"
        }
        pod_payload["metadata"].update(
            uid="pod-uid",
            ownerReferences=[{"kind": "Job", "uid": "demo-uid", "controller": True}],
        )
    responses = {
        workload_path: workload_payload,
        pods_path: {"items": [pod_payload]},
        pod_path: pod_payload,
    }
    if related_path is not None:
        responses[f"/apis/apps/v1/namespaces/demo-ns/{related_path}"] = {"kind": related_path}

    class RecordingClient:
        """Return path-keyed API payloads while retaining exact selectors."""

        def __init__(self) -> None:
            self.calls = []

        def request(self, path, *, query=None):
            self.calls.append((path, query))
            return responses[path]

    client = RecordingClient()
    captured_pods = []
    monkeypatch.setattr(
        k8s_failure_capture,
        "_capture_pod_logs",
        lambda _client, _bundle_dir, namespace, payload, tail_lines: captured_pods.append(
            (namespace, payload, tail_lines)
        ),
    )

    k8s_failure_capture.capture_workload_bundle(
        client,
        tmp_path,
        "demo-ns",
        resource_type=resource_type,
        resource_name="demo",
        tail_lines=27,
    )

    expected_calls = [(workload_path, None)]
    if related_path is not None:
        expected_calls.append(
            (
                f"/apis/apps/v1/namespaces/demo-ns/{related_path}",
                {"labelSelector": selector},
            )
        )
        assert json.loads((tmp_path / related_output).read_text(encoding="utf-8")) == {
            "kind": related_path
        }
    expected_calls.extend(
        [
            (pods_path, {"labelSelector": selector}),
            (pod_path, None),
        ]
    )
    if resource_type == "job":
        expected_calls.append((pod_path, None))
    assert client.calls == expected_calls
    assert json.loads((tmp_path / f"{resource_type}.json").read_text(encoding="utf-8")) == (
        workload_payload
    )
    assert json.loads((tmp_path / "pods.json").read_text(encoding="utf-8")) == {
        "items": [pod_payload]
    }
    assert captured_pods == [("demo-ns", pod_payload, 27)]


def test_job_capture_keeps_owned_pods_and_skips_unavailable_logs(tmp_path, monkeypatch):
    """A shared label and a reused Pod name cannot change the captured owners."""

    def pod(name, uid, owner):
        return {
            "metadata": {
                "name": name,
                "uid": uid,
                "ownerReferences": [{"kind": "Job", "uid": owner, "controller": True}],
            }
        }

    current = pod("current", "pod-current", "job-new")
    old = pod("old", "pod-old", "job-old")
    replaced = pod("replaced", "pod-previous", "job-new")
    changed_during_logs = pod("changed-during-logs", "pod-during-logs", "job-new")
    gone = pod("gone", "pod-gone", "job-new")
    pod_path = "/api/v1/namespaces/demo-ns/pods"
    workload_path = "/apis/batch/v1/namespaces/demo-ns/jobs/demo"
    requests = []

    class RecordingClient:
        def request(self, path, *, query=None):
            requests.append((path, query))
            if path == pod_path + "/gone":
                raise k8s_service_account.KubernetesApiError("GET", path, 404, "gone")
            if path == pod_path + "/changed-during-logs":
                if requests.count((path, None)) == 1:
                    return changed_during_logs
                return pod("changed-during-logs", "pod-now-replaced", "job-new")
            return {
                workload_path: {
                    "metadata": {"uid": "job-new"},
                    "spec": {
                        "selector": {
                            "matchExpressions": [
                                {
                                    "key": "custom",
                                    "operator": "In",
                                    "values": ["demo", "other"],
                                },
                                {"key": "ready", "operator": "Exists"},
                                {"key": "suspend", "operator": "DoesNotExist"},
                                {"key": "hold", "operator": "NotIn", "values": ["active"]},
                            ]
                        }
                    },
                },
                pod_path: {"items": [current, old, replaced, changed_during_logs, gone]},
                pod_path + "/current": current,
                pod_path + "/replaced": pod("replaced", "pod-replacement", "job-new"),
            }[path]

    def record_log(_client, root, _namespace, payload, _tail):
        (root / f"{payload['metadata']['name']}-logs.txt").write_text("captured\n")

    monkeypatch.setattr(k8s_failure_capture, "_capture_pod_logs", record_log)
    k8s_failure_capture.capture_workload_bundle(
        RecordingClient(),
        tmp_path,
        "demo-ns",
        resource_type="job",
        resource_name="demo",
        tail_lines=27,
    )

    assert requests[1] == (
        pod_path,
        {"labelSelector": "custom in (demo,other),ready,!suspend,hold notin (active)"},
    )
    assert (pod_path + "/old", None) not in requests
    assert json.loads((tmp_path / "pods.json").read_text()) == {
        "items": [current, replaced, changed_during_logs, gone]
    }
    assert [path.name for path in tmp_path.glob("*-logs.txt")] == ["current-logs.txt"]


def test_reused_job_name_does_not_open_replacement_pods(tmp_path):
    """Reject a replacement at the primary Job read before traversing its dependents."""
    calls = []

    class RecordingClient:
        def request(self, path):
            calls.append(path)
            return {"metadata": {"uid": "job-new"}}

    assert (
        k8s_failure_capture.capture_workload_bundle(
            RecordingClient(),
            tmp_path,
            "demo-ns",
            resource_type="job",
            resource_name="demo",
            tail_lines=27,
            expected_job_uid="job-old",
        )
        is False
    )
    assert calls == ["/apis/batch/v1/namespaces/demo-ns/jobs/demo"]
    assert not list(tmp_path.iterdir())


def test_workload_capture_fails_closed_without_a_controller_selector(tmp_path) -> None:
    """Keep selector-free controllers from widening dependent or Pod reads."""

    class RecordingClient:
        """Return one selector-free Deployment and reject every wider request."""

        def __init__(self) -> None:
            self.calls = []

        def request(self, path, *, query=None):
            self.calls.append((path, query))
            assert len(self.calls) == 1
            return {"spec": {"selector": {}}}

    client = RecordingClient()
    k8s_failure_capture.capture_workload_bundle(
        client,
        tmp_path,
        "demo-ns",
        resource_type="deployment",
        resource_name="demo",
        tail_lines=27,
    )

    assert client.calls == [("/apis/apps/v1/namespaces/demo-ns/deployments/demo", None)]
    assert sorted(path.name for path in tmp_path.iterdir()) == ["deployment.json"]


def test_workload_capture_rejects_an_unknown_kind(tmp_path) -> None:
    """Reject unsupported kinds before issuing a Kubernetes API request."""

    with pytest.raises(ValueError, match="unsupported workload resource type: cronjob"):
        k8s_failure_capture.capture_workload_bundle(
            object(),
            tmp_path,
            "demo-ns",
            resource_type="cronjob",  # type: ignore[arg-type]
            resource_name="demo",
            tail_lines=27,
        )


def test_bundle_artifact_owner_writes_log_text(tmp_path) -> None:
    """Persist log text without making workload capture own filesystem writes."""

    text_path = tmp_path / "nested" / "pod.log"

    k8s_failure_bundle_artifacts.write_text(text_path, "raw log")

    assert text_path.read_text(encoding="utf-8") == "raw log"


def test_bundle_artifact_owner_materializes_current_and_failed_previous_logs(tmp_path) -> None:
    """Keep one missing previous log as an artifact without aborting Pod materialization."""

    class RecordingClient:
        """Record log requests while simulating an unavailable previous container log."""

        def request(self, path, *, query, response_json, accept_header):
            """Return current logs and reject previous-log requests."""

            assert path == "/api/v1/namespaces/demo/pods/pod/name/log"
            assert response_json is False
            assert accept_header == "*/*"
            if query.get("previous") == "true":
                raise RuntimeError("previous log unavailable")
            return "current log\n"

    k8s_failure_bundle_artifacts.capture_pod_logs(
        RecordingClient(),
        tmp_path,
        "demo",
        {
            "metadata": {"name": "pod/name"},
            "spec": {"containers": [{"name": "main/container"}]},
        },
        25,
    )

    assert (tmp_path / "pod-name-pod.json").is_file()
    assert (tmp_path / "pod-name-main-container-logs.txt").read_text(encoding="utf-8") == (
        "current log\n"
    )
    assert (tmp_path / "pod-name-main-container-previous-logs.txt").read_text(
        encoding="utf-8"
    ) == "ERROR: previous log unavailable\n"


def test_failed_init_logs_are_preserved_alongside_regular_logs(tmp_path, monkeypatch) -> None:
    """Retain startup diagnostics when a regular container never starts."""
    context = ssl.create_default_context()
    requests = []

    def api(request, *, context: object, timeout: int):
        assert context is expected_context
        assert timeout == 20
        assert request.get_header("Authorization") == "Bearer fixture-token"
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        assert query["tailLines"] == ["25"]
        assert query["timestamps"] == ["true"]
        container = query["container"][0]
        previous = query.get("previous") == ["true"]
        requests.append((container, previous))
        if container == "prepare-data" and previous:
            raise urllib.error.HTTPError(
                request.full_url,
                400,
                "Bad Request",
                Message(),
                io.BytesIO(b"no previous init container log"),
            )
        return io.BytesIO(
            f"{container} {'previous' if previous else 'current'} log\n".encode()
        )

    expected_context = context
    monkeypatch.setattr(k8s_service_account.urllib.request, "urlopen", api)
    client = k8s_service_account.KubernetesServiceAccountClient(
        base_url="https://api.example.test", token="fixture-token", context=context
    )
    k8s_failure_bundle_artifacts.capture_pod_logs(
        client,
        tmp_path,
        "demo",
        {
            "metadata": {"name": "failed-pod"},
            "spec": {
                "initContainers": [{"name": "prepare-data"}],
                "containers": [{"name": "main"}],
            },
        },
        25,
    )
    assert (
        tmp_path / "failed-pod-prepare-data-logs.txt"
    ).read_text() == "prepare-data current log\n"
    assert (
        "no previous init container log"
        in (tmp_path / "failed-pod-prepare-data-previous-logs.txt").read_text()
    )
    assert (tmp_path / "failed-pod-main-logs.txt").read_text() == "main current log\n"
    assert (
        tmp_path / "failed-pod-main-previous-logs.txt"
    ).read_text() == "main previous log\n"
    assert set(requests) == {
        ("prepare-data", False),
        ("prepare-data", True),
        ("main", False),
        ("main", True),
    }


def test_init_transport_failure_keeps_regular_log_artifacts(tmp_path, monkeypatch) -> None:
    """Keep the existing regular logs when a later init-log read cannot connect."""

    def api(request, *, context: object, timeout: int):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        if query["container"] == ["prepare-data"]:
            raise urllib.error.URLError("fixture connection lost")
        return io.BytesIO(b"regular log\n")

    monkeypatch.setattr(k8s_service_account.urllib.request, "urlopen", api)
    client = k8s_service_account.KubernetesServiceAccountClient(
        base_url="https://api.example.test",
        token="fixture-token",
        context=ssl.create_default_context(),
    )
    with pytest.raises(urllib.error.URLError, match="fixture connection lost"):
        k8s_failure_bundle_artifacts.capture_pod_logs(
            client,
            tmp_path,
            "demo",
            {
                "metadata": {"name": "failed-pod"},
                "spec": {
                    "initContainers": [{"name": "prepare-data"}],
                    "containers": [{"name": "main"}],
                },
            },
            25,
        )
    assert (tmp_path / "failed-pod-main-logs.txt").read_text() == "regular log\n"
    assert (tmp_path / "failed-pod-main-previous-logs.txt").read_text() == "regular log\n"


def _uploads(monkeypatch, *answers):
    """Answer each PUT in order, and record the requests and the waits."""
    pending, calls, waits = list(answers), [], []

    def urlopen(request, *, timeout):
        calls.append((request, timeout))
        answer = pending.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return io.BytesIO()

    monkeypatch.setattr(failure_log_upload.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(failure_log_upload.time, "sleep", waits.append)
    uploader = failure_log_upload.S3Uploader(
        "https://s3.example.test", "bucket", "fixture-access", "fixture-secret"
    )
    return uploader, pending, calls, waits


@pytest.mark.parametrize(
    "fault",
    [
        urllib.error.URLError(ssl.SSLEOFError(8, "EOF occurred in violation of protocol")),
        urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer")),
        ConnectionResetError(104, "Connection reset by peer"),
    ],
    ids=["tls-eof", "reset", "reset-while-reading"],
)
def test_upload_retries_an_instant_connection_fault(tmp_path, monkeypatch, fault) -> None:
    """On December 9 a TLS EOF stopped a bundle upload, and only the sweeper kept the log."""
    path = tmp_path / "stderr.log"
    path.write_bytes(b"captured command failure")
    uploader, pending, calls, waits = _uploads(monkeypatch, fault, fault, None)
    uploader.upload_file(path, "key")
    assert not pending and waits == [1, 2]
    assert [timeout for _, timeout in calls] == [60, 60, 60]
    assert {request.data for request, _ in calls} == {b"captured command failure"}
    assert len({id(request) for request, _ in calls}) == 3


def test_upload_stops_after_three_instant_faults(tmp_path, monkeypatch) -> None:
    """A lasting fault raises its own error, so the caller can record it."""
    path = tmp_path / "stderr.log"
    path.write_bytes(b"failure")
    fault = urllib.error.URLError(ssl.SSLEOFError(8, "EOF occurred in violation of protocol"))
    uploader, _, calls, waits = _uploads(monkeypatch, fault, fault, fault)
    with pytest.raises(urllib.error.URLError) as caught:
        uploader.upload_file(path, "key")
    assert caught.value is fault and len(calls) == 3 and waits == [1, 2]


@pytest.mark.parametrize(
    "fault",
    [
        urllib.error.URLError(TimeoutError("The handshake operation timed out")),
        urllib.error.URLError(ConnectionRefusedError(111, "Connection refused")),
    ],
    ids=["timeout", "refused"],
)
def test_upload_does_not_retry_a_slow_or_permanent_fault(tmp_path, monkeypatch, fault) -> None:
    """A timeout costs 60 seconds, so a retry would pass the helper's 30-second limit."""
    path = tmp_path / "stderr.log"
    path.write_bytes(b"failure")
    uploader, _, calls, waits = _uploads(monkeypatch, fault)
    with pytest.raises(urllib.error.URLError) as caught:
        uploader.upload_file(path, "key")
    assert caught.value is fault and len(calls) == 1 and not waits
