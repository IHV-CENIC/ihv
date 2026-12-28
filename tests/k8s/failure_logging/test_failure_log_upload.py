"""Focused tests for failure-log upload transport, settings, and owner boundaries."""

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


def test_archive_object_read_takes_its_timeout(monkeypatch):
    """Keep 5 seconds for an archive read by default, and pass a longer one through."""
    timeouts = []

    def open_request(request, *, timeout):
        timeouts.append(timeout)
        return io.BytesIO(b"{}")

    monkeypatch.setattr(
        failure_log_upload.urllib.request,
        "build_opener",
        lambda *_: SimpleNamespace(open=open_request),
    )
    store = failure_log_upload.S3Uploader("https://s3.example.test", "bucket", "key", "secret")

    assert store.read_object("folder/capture-complete.json", maximum=16) == b"{}"
    assert store.read_object("folder/capture-complete.json", maximum=16, timeout=30) == b"{}"
    assert timeouts == [failure_log_upload.READ_TIMEOUT_SECONDS, 30] == [5.0, 30]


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
        "list_items",
        "related_events",
        "write_bundle_file",
        "write_job_events",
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


def test_publish_bundle_uploads_the_completion_marker_last(tmp_path):
    """A reader that finds the marker can rely on every bundle file being stored."""
    events: list[tuple[str, str]] = []

    class Store:
        def upload_directory(self, directory: Path, prefix: str) -> None:
            names = sorted(path.name for path in directory.iterdir())
            events.append(("directory", f"{prefix}:{','.join(names)}"))

        def upload_file(self, path: Path, object_key: str) -> None:
            events.append(("file", f"{object_key}={path.read_text()}"))

    (tmp_path / "job.json").write_text("{}\n")
    receipt = failure_log_upload.bundle_receipt(
        "bucket", "_logs/job/ns/job-1/20261213T000000Z"
    )

    returned = failure_log_upload.publish_bundle(
        Store(),
        tmp_path,
        "_logs/job/ns/job-1/20261213T000000Z",
        receipt,
        before_marker=lambda: events.append(("stage", "completion_upload")),
    )

    assert returned is receipt
    assert events == [
        ("directory", "_logs/job/ns/job-1/20261213T000000Z:job.json"),
        ("stage", "completion_upload"),
        (
            "file",
            "_logs/job/ns/job-1/20261213T000000Z/capture-complete.json="
            + json.dumps(receipt)
            + "\n",
        ),
    ]


def test_bundle_receipt_names_the_folder_with_one_final_slash():
    """The sweeper passes a prefix and the alert lookup a folder, and both get one receipt."""
    assert failure_log_upload.bundle_receipt("b", "_logs/job/x/20261213T000000Z") == (
        failure_log_upload.bundle_receipt("b", "_logs/job/x/20261213T000000Z/")
    )
    assert failure_log_upload.bundle_receipt("b", "p", "resource_missing_outcome_unknown") == {
        "s3_prefix": "s3://b/p/",
        "status": "resource_missing_outcome_unknown",
    }
