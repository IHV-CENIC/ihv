"""Tests for Kubernetes annotation-backed failure-alert transition state."""

from __future__ import annotations

from email.message import Message

import io
import json
from pathlib import Path
import ssl
import time
import urllib.error
from typing import Any

import pytest

from k8s.failure_logging import k8s_failure_alert_state_kubernetes as kubernetes_state
from k8s.runtime import k8s_service_account


class _Response:
    """Provide the context-manager response interface used by ``urlopen``."""

    def __init__(self, payload: dict[str, Any]) -> None:
        """Encode one response payload for a fake API request."""

        self._body = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> "_Response":
        """Return this response when entering the request context."""

        return self

    def __exit__(self, *_: object) -> None:
        """Leave the fake request context without suppressing errors."""

    def read(self) -> bytes:
        """Return the encoded Kubernetes response body."""

        return self._body


def test_kubernetes_annotation_store_reads_and_patches_state(monkeypatch) -> None:
    """Use authenticated GET and merge PATCH requests for one named CronJob."""

    state = {
        "version": 1,
        "resources": {
            "stable": {
                "status": "failing",
            }
        },
    }
    responses = [
        {
            "metadata": {
                "annotations": {
                    kubernetes_state.ANNOTATION_KEY: json.dumps(state),
                }
            }
        },
        {},
    ]
    requests: list[Any] = []

    def fake_urlopen(request, *, context, timeout):
        """Capture one API request and return the next fake response."""

        assert context is tls_context
        assert timeout == 20
        requests.append(request)
        return _Response(responses.pop(0))

    tls_context = ssl.create_default_context()
    monkeypatch.setattr(k8s_service_account.urllib.request, "urlopen", fake_urlopen)
    store = kubernetes_state.KubernetesAnnotationStateStore(
        client=k8s_service_account.KubernetesServiceAccountClient(
            base_url="https://10.0.0.1:443",
            token="projected-token",
            context=tls_context,
        ),
        namespace="ihv-cenic",
        resource_name="map-dagster-run-pod-health",
    )

    assert store.load() == state
    store.write(state)

    get_request, patch_request = requests
    expected_url = (
        "https://10.0.0.1:443/apis/batch/v1/namespaces/ihv-cenic/cronjobs/"
        "map-dagster-run-pod-health"
    )
    assert get_request.full_url == expected_url
    assert get_request.method == "GET"
    assert get_request.get_header("Authorization") == "Bearer projected-token"
    assert patch_request.full_url == expected_url
    assert patch_request.method == "PATCH"
    assert patch_request.get_header("Content-type") == "application/merge-patch+json"
    patch = json.loads(patch_request.data)
    assert (
        json.loads(patch["metadata"]["annotations"][kubernetes_state.ANNOTATION_KEY]) == state
    )


def test_kubernetes_annotation_store_resets_malformed_state(monkeypatch, capsys) -> None:
    """Reset an invalid annotation without losing the opportunity to alert."""

    tls_context = ssl.create_default_context()
    store = kubernetes_state.KubernetesAnnotationStateStore(
        client=k8s_service_account.KubernetesServiceAccountClient(
            base_url="https://10.0.0.1:443",
            token="projected-token",
            context=tls_context,
        ),
        namespace="ihv-cenic",
        resource_name="map-dagster-run-pod-health",
    )
    monkeypatch.setattr(
        kubernetes_state.KubernetesAnnotationStateStore,
        "_request",
        lambda *_args, **_kwargs: {
            "metadata": {"annotations": {kubernetes_state.ANNOTATION_KEY: "not-json"}}
        },
    )

    assert store.load() == {"version": 1, "resources": {}}
    assert "invalid JSON" in capsys.readouterr().err


def test_kubernetes_annotation_store_builds_from_projected_identity(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Resolve the API endpoint, token, and cluster CA from the pod environment."""

    service_account_dir = tmp_path / "service-account"
    service_account_dir.mkdir()
    (service_account_dir / "token").write_text(" projected-token\n", encoding="utf-8")
    (service_account_dir / "ca.crt").write_text("fake-ca", encoding="utf-8")
    tls_context = ssl.create_default_context()
    requested_ca_files: list[str] = []

    def fake_build_service_account_ssl_context(ca_path: Path):
        """Record the projected CA path and return a reusable test context."""

        requested_ca_files.append(str(ca_path))
        return tls_context

    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    monkeypatch.setenv("KUBERNETES_SERVICE_PORT_HTTPS", "6443")
    monkeypatch.setenv("KUBERNETES_SERVICEACCOUNT_DIR", str(service_account_dir))
    monkeypatch.setattr(
        k8s_service_account,
        "build_service_account_ssl_context",
        fake_build_service_account_ssl_context,
    )

    store = kubernetes_state.KubernetesAnnotationStateStore.from_environment(
        namespace="ihv-cenic",
        resource_type="cronjob",
        resource_name="map-dagster-run-pod-health",
    )

    assert store.client.base_url == "https://10.0.0.1:6443"
    assert store.client.token == "projected-token"
    assert store.client.context is tls_context
    assert requested_ca_files == [str(service_account_dir / "ca.crt")]


@pytest.mark.parametrize(
    ("host", "token", "message"),
    [
        ("", "projected-token", "KUBERNETES_SERVICE_HOST is required"),
        ("10.0.0.1", " \n", "service-account token is empty"),
    ],
    ids=["no-service-host", "empty-token"],
)
def test_kubernetes_annotation_store_requires_an_in_cluster_identity(
    tmp_path: Path, monkeypatch, host: str, token: str, message: str
) -> None:
    """Refuse the shared client's default host and an empty projected token."""

    service_account_dir = tmp_path / "service-account"
    service_account_dir.mkdir()
    (service_account_dir / "token").write_text(token, encoding="utf-8")
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", host)
    monkeypatch.setenv("KUBERNETES_SERVICEACCOUNT_DIR", str(service_account_dir))
    monkeypatch.setattr(
        k8s_service_account,
        "build_service_account_ssl_context",
        lambda _ca_path: ssl.create_default_context(),
    )

    with pytest.raises(ValueError, match=message):
        kubernetes_state.KubernetesAnnotationStateStore.from_environment(
            namespace="ihv-cenic",
            resource_type="cronjob",
            resource_name="map-dagster-run-pod-health",
        )


def test_kubernetes_annotation_store_preserves_owner_specific_http_error() -> None:
    """Translate the shared transport error into the alert-state diagnostic contract."""

    class RejectingClient:
        """Reject every request with one typed Kubernetes API error."""

        def request(self, path, **_kwargs):
            raise k8s_service_account.KubernetesApiError("GET", path, 403, "forbidden")

    store = kubernetes_state.KubernetesAnnotationStateStore(
        client=RejectingClient(),  # type: ignore[arg-type]
        namespace="ihv-cenic",
        resource_name="map-dagster-run-pod-health",
    )

    with pytest.raises(
        RuntimeError,
        match="Kubernetes alert-state GET failed with HTTP 403: forbidden",
    ):
        store.load()


def test_kubernetes_annotation_store_rejects_non_cronjob_identity(monkeypatch) -> None:
    """Limit shared API state to the stable resource type implemented by the backend."""

    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")

    with pytest.raises(ValueError, match="only a stable cronjob"):
        kubernetes_state.KubernetesAnnotationStateStore.from_environment(
            namespace="ihv-cenic",
            resource_type="pod",
            resource_name="ephemeral-pod",
        )


def test_large_state_roundtrips_within_the_shared_annotation_budget() -> None:
    """Keep full alert history when the CronJob also carries deployment annotations."""
    state = {
        "version": 1,
        "resources": {
            f"alert-{index}": {
                "status": "failing" if index % 2 else "ok",
                "last_reason": f"alert {index}: " + "retained native diagnostic " * 50,
                "last_seen_at": "2026-10-12T22:00:00Z",
            }
            for index in range(260)
        },
        "prometheus_alert_recovery_candidates": {"pending": "unchanged"},
    }
    annotations = {"kubectl.kubernetes.io/last-applied-configuration": "x" * 5400}

    class BudgetClient:
        def request(self, _path, *, method, payload=None, **_kwargs):
            if method == "PATCH":
                proposed = {**annotations, **payload["metadata"]["annotations"]}
                size = sum(len(k.encode()) + len(v.encode()) for k, v in proposed.items())
                if size > 262144:
                    raise k8s_service_account.KubernetesApiError(
                        method, _path, 422, "metadata.annotations: Too long"
                    )
                annotations.update(proposed)
            return {"metadata": {"annotations": dict(annotations)}}

    store = kubernetes_state.KubernetesAnnotationStateStore(
        client=BudgetClient(),  # type: ignore[arg-type]
        namespace="nrp-thingsboard",
        resource_name="email",
    )
    store.write(state)
    assert store.load() == state
    assert annotations["kubectl.kubernetes.io/last-applied-configuration"] == "x" * 5400
    assert len(annotations[kubernetes_state.ANNOTATION_KEY].encode()) < 32768


@pytest.mark.parametrize("encoded", ["zlib-base64:invalid!", "zlib-base64:eA=="])
def test_annotation_store_rejects_corrupt_compressed_state(monkeypatch, capsys, encoded):
    """Reject damaged encodings without accepting a partial alert document."""
    store = kubernetes_state.KubernetesAnnotationStateStore(
        client=None, namespace="nrp-thingsboard", resource_name="email"
    )
    monkeypatch.setattr(
        kubernetes_state.KubernetesAnnotationStateStore,
        "_request",
        lambda *_args, **_kwargs: {
            "metadata": {"annotations": {kubernetes_state.ANNOTATION_KEY: encoded}}
        },
    )
    assert store.load() == {"version": 1, "resources": {}}
    assert "invalid JSON or encoding" in capsys.readouterr().err


def test_annotation_store_rejects_state_beyond_reader_limit():
    """Fail before writing a document the bounded reader cannot recover."""
    store = kubernetes_state.KubernetesAnnotationStateStore(
        client=None, namespace="nrp-thingsboard", resource_name="email"
    )
    with pytest.raises(ValueError, match="uncompressed size"):
        store.write({"resources": {"large": "x" * kubernetes_state.MAX_STATE_BYTES}})


@pytest.mark.parametrize("damage", ["trailing", "decoded_limit", "invalid_utf8"])
def test_compressed_reader_rejects_incomplete_or_out_of_budget_documents(
    monkeypatch, capsys, damage
):
    """Keep damaged envelopes from becoming accepted or partially decoded state."""
    import base64
    import zlib

    payload = json.dumps({"resources": {"large": "x" * 128}}).encode()
    if damage == "invalid_utf8":
        payload = b"\xff"
    packed = zlib.compress(payload)
    if damage == "trailing":
        packed += b"extra"
    elif damage == "decoded_limit":
        monkeypatch.setattr(kubernetes_state, "MAX_STATE_BYTES", 64)
    encoded = kubernetes_state.COMPRESSED_STATE_PREFIX + base64.b64encode(packed).decode()
    store = kubernetes_state.KubernetesAnnotationStateStore(
        client=None, namespace="nrp-thingsboard", resource_name="email"
    )
    monkeypatch.setattr(
        kubernetes_state.KubernetesAnnotationStateStore,
        "_request",
        lambda *_args, **_kwargs: {
            "metadata": {"annotations": {kubernetes_state.ANNOTATION_KEY: encoded}}
        },
    )
    assert store.load() == {"version": 1, "resources": {}}
    assert "invalid JSON or encoding" in capsys.readouterr().err


@pytest.mark.parametrize(
    "failures",
    [(429,), (429, 429), ("connect timeout",), ("read timeout",), (429, "connect timeout")],
)
def test_state_read_recovers_from_transient_failures_without_changing_state(
    monkeypatch, failures
):
    """Recover the existing annotation after bounded throttling or one timeout."""
    state = {
        "version": 1,
        "resources": {"original": {"status": "failing", "last_reason": "retained"}},
        "prometheus_alert_recovery_candidates": {"original": 2},
        "accepted_delivery_outbox": [{"delivery_id": "original-delivery"}],
    }
    requests = []
    sleeps = []
    errors = []
    context = ssl.create_default_context()

    def api(request, *, context: object, timeout: int):
        assert context is tls_context
        assert timeout == 20
        assert request.method == "GET"
        assert request.data is None
        assert request.get_header("Authorization") == "Bearer projected-token"
        requests.append(request.full_url)
        if len(requests) <= len(failures):
            failure = failures[len(requests) - 1]
            if failure == "connect timeout":
                raise urllib.error.URLError(TimeoutError("timed out"))
            if failure == "read timeout":
                raise TimeoutError("timed out")
            error = urllib.error.HTTPError(
                request.full_url,
                failure,
                "Too Many Requests",
                Message(),
                io.BytesIO(b"throttled"),
            )
            errors.append(error)
            raise error
        return _Response(
            {"metadata": {"annotations": {kubernetes_state.ANNOTATION_KEY: json.dumps(state)}}}
        )

    tls_context = context
    monkeypatch.setattr(k8s_service_account.urllib.request, "urlopen", api)
    monkeypatch.setattr(time, "sleep", sleeps.append)
    store = kubernetes_state.KubernetesAnnotationStateStore(
        client=k8s_service_account.KubernetesServiceAccountClient(
            base_url="https://10.0.0.1:443", token="projected-token", context=context
        ),
        namespace="nrp-thingsboard",
        resource_name="ihv-prometheus-alert-email",
    )
    assert store.load() == state
    assert len(requests) == len(failures) + 1
    assert len(set(requests)) == 1
    assert sleeps == [1, 2][: len(failures)]
    assert all(error.fp.closed for error in errors)


@pytest.mark.parametrize(
    ("operation", "status", "attempts", "delays"),
    [("GET", 429, 3, [1, 2]), ("GET", 403, 1, []), ("GET", 500, 1, []), ("PATCH", 429, 1, [])],
)
def test_state_rejections_keep_the_retry_bound_and_never_repeat_writes(
    monkeypatch, operation, status, attempts, delays
):
    """Fail closed after throttled reads and preserve one-attempt mutation semantics."""
    requests = []
    sleeps = []

    def api(request, **_kwargs):
        requests.append(request)
        raise urllib.error.HTTPError(
            request.full_url, status, "rejected", Message(), io.BytesIO(b"retained rejection")
        )

    monkeypatch.setattr(k8s_service_account.urllib.request, "urlopen", api)
    monkeypatch.setattr(time, "sleep", sleeps.append)
    store = kubernetes_state.KubernetesAnnotationStateStore(
        client=k8s_service_account.KubernetesServiceAccountClient(
            base_url="https://10.0.0.1:443",
            token="projected-token",
            context=ssl.create_default_context(),
        ),
        namespace="nrp-thingsboard",
        resource_name="ihv-prometheus-alert-email",
    )
    with pytest.raises(
        RuntimeError,
        match=f"alert-state {operation} failed with HTTP {status}: retained rejection",
    ):
        if operation == "GET":
            store.load()
        else:
            store.write({"version": 1, "resources": {"original": {"status": "failing"}}})
    assert len(requests) == attempts
    assert sleeps == delays
    assert all(request.method == operation for request in requests)
    if operation == "PATCH":
        assert json.loads(requests[0].data) == {
            "metadata": {
                "annotations": {
                    kubernetes_state.ANNOTATION_KEY: (
                        '{"resources":{"original":{"status":"failing"}},"version":1}'
                    )
                }
            }
        }


@pytest.mark.parametrize(
    ("operation", "failures", "attempts"),
    [
        ("GET", (TimeoutError, TimeoutError), 2),
        ("GET", (429, 429, TimeoutError), 3),
        ("GET", (ConnectionRefusedError,), 1),
        ("PATCH", (TimeoutError,), 1),
    ],
)
def test_state_transport_failure_preserves_original_error_and_retry_bound(
    monkeypatch, operation, failures, attempts
):
    """Retry only a timed-out read and never replay an uncertain write."""
    methods = []
    sleeps = []
    transport_errors = []

    def api(request, **_kwargs):
        error = failures[len(methods)]
        methods.append(request.method)
        if error == 429:
            raise urllib.error.HTTPError(
                request.full_url, 429, "Too Many Requests", Message(), io.BytesIO(b"throttled")
            )
        failure = urllib.error.URLError(error("transport failure"))
        transport_errors.append(failure)
        raise failure

    monkeypatch.setattr(k8s_service_account.urllib.request, "urlopen", api)
    monkeypatch.setattr(time, "sleep", sleeps.append)
    store = kubernetes_state.KubernetesAnnotationStateStore(
        client=k8s_service_account.KubernetesServiceAccountClient(
            base_url="https://10.0.0.1:443",
            token="projected-token",
            context=ssl.create_default_context(),
        ),
        namespace="nrp-thingsboard",
        resource_name="ihv-prometheus-alert-email",
    )
    with pytest.raises(urllib.error.URLError) as caught:
        if operation == "GET":
            store.load()
        else:
            store.write({"version": 1, "resources": {}})
    assert caught.value is transport_errors[-1]
    assert methods == [operation] * attempts
    assert sleeps == [1, 2][: attempts - 1]
