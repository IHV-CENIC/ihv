"""Tests for Kubernetes service-account TLS context construction."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any
import urllib.error

import pytest
import urllib3

from k8s.runtime import k8s_service_account

from tests.support.http_response_support import FakeHTTPResponse


class _Context:
    """Provide the verification flags mutated by the context builder."""

    verify_flags = 0b111


@pytest.mark.parametrize("override", [False, True], ids=["projected-mount", "env-override"])
def test_service_account_client_builds_from_one_service_account_directory(
    tmp_path: Path,
    monkeypatch,
    override: bool,
) -> None:
    """Use the default endpoint and the token and CA of one service-account directory.

    ``KUBERNETES_SERVICEACCOUNT_DIR`` replaces the projected mount when it is set.
    """

    service_account_dir = tmp_path / "service-account"
    service_account_dir.mkdir()
    (service_account_dir / "token").write_text(" projected-token\n", encoding="utf-8")
    context = _Context()
    requested_ca_paths: list[Path] = []

    def fake_context(ca_path: Path) -> _Context:
        """Record the CA path and return the shared fake context."""

        requested_ca_paths.append(ca_path)
        return context

    monkeypatch.setattr(
        k8s_service_account,
        "SERVICE_ACCOUNT_DIRECTORY",
        tmp_path / "unused-mount" if override else service_account_dir,
    )
    if override:
        monkeypatch.setenv("KUBERNETES_SERVICEACCOUNT_DIR", str(service_account_dir))
    else:
        monkeypatch.delenv("KUBERNETES_SERVICEACCOUNT_DIR", raising=False)
    monkeypatch.setattr(k8s_service_account, "build_service_account_ssl_context", fake_context)
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.delenv("KUBERNETES_SERVICE_PORT_HTTPS", raising=False)

    client = k8s_service_account.KubernetesServiceAccountClient.from_environment()

    assert client.base_url == "https://kubernetes.default.svc:443"
    assert client.token == "projected-token"
    assert client.context is context
    assert requested_ca_paths == [service_account_dir / "ca.crt"]


def test_service_account_client_reads_the_rotated_token(tmp_path: Path, monkeypatch) -> None:
    """Reuse the client while kubelet rotates the file that supplies its bearer token."""
    token = tmp_path / "token"
    token.write_text("first", encoding="utf-8")
    monkeypatch.setenv("KUBERNETES_SERVICEACCOUNT_DIR", str(tmp_path))
    monkeypatch.setattr(
        k8s_service_account, "build_service_account_ssl_context", lambda _: _Context()
    )
    client = k8s_service_account.KubernetesServiceAccountClient.from_environment()
    token.write_text("second", encoding="utf-8")

    def urlopen(request, **_kwargs: Any) -> FakeHTTPResponse:
        assert request.get_header("Authorization") == "Bearer second"
        return FakeHTTPResponse.from_json({})

    monkeypatch.setattr(k8s_service_account.urllib.request, "urlopen", urlopen)
    assert client.request("/api/v1/pods/test") == {}


def test_service_account_client_encodes_json_text_query_and_patch(monkeypatch) -> None:
    """Share exact GET, log-text, and merge-PATCH request mechanics."""

    requests: list[Any] = []
    responses = [
        FakeHTTPResponse.from_json({"kind": "PodList"}),
        FakeHTTPResponse(b"current log\n"),
        FakeHTTPResponse(b"{}"),
    ]
    context = _Context()

    def fake_urlopen(request, *, context: object, timeout: int) -> FakeHTTPResponse:
        assert context is context_owner
        assert timeout == (20, 2, 20)[len(requests)]
        requests.append(request)
        return responses.pop(0)

    context_owner = context
    monkeypatch.setattr(k8s_service_account.urllib.request, "urlopen", fake_urlopen)
    client = k8s_service_account.KubernetesServiceAccountClient(
        base_url="https://10.0.0.1:443",
        token="projected-token",
        context=context,  # type: ignore[arg-type]
    )

    assert client.request("/api/v1/pods", query={"labelSelector": "app=demo"}) == {
        "kind": "PodList"
    }
    assert (
        client.request(
            "/api/v1/pods/demo/log",
            query={"tailLines": "25"},
            response_json=False,
            accept_header="*/*",
            timeout=2,
        )
        == "current log\n"
    )
    assert (
        client.request(
            "/apis/batch/v1/cronjobs/demo",
            method="PATCH",
            payload={"metadata": {"annotations": {"state": "ready"}}},
            content_type="application/merge-patch+json",
        )
        == {}
    )

    get_request, log_request, patch_request = requests
    assert get_request.full_url.endswith("/api/v1/pods?labelSelector=app%3Ddemo")
    assert get_request.get_header("Accept") == "application/json"
    assert get_request.get_header("Authorization") == "Bearer projected-token"
    assert log_request.full_url.endswith("/api/v1/pods/demo/log?tailLines=25")
    assert log_request.get_header("Accept") == "*/*"
    assert patch_request.method == "PATCH"
    assert patch_request.get_header("Content-type") == "application/merge-patch+json"
    assert json.loads(patch_request.data) == {"metadata": {"annotations": {"state": "ready"}}}


def test_service_account_client_exposes_typed_http_rejection(monkeypatch) -> None:
    """Retain status, method, path, and response detail for owner-specific diagnostics."""

    error = urllib.error.HTTPError(
        "https://10.0.0.1:443/api/v1/pods",
        403,
        "Forbidden",
        {},
        io.BytesIO(b"denied"),
    )
    monkeypatch.setattr(
        k8s_service_account.urllib.request,
        "urlopen",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(error),
    )
    client = k8s_service_account.KubernetesServiceAccountClient(
        base_url="https://10.0.0.1:443",
        token="projected-token",
        context=_Context(),  # type: ignore[arg-type]
    )

    with pytest.raises(
        k8s_service_account.KubernetesApiError,
        match="HTTP 403 for /api/v1/pods: denied",
    ) as exc_info:
        client.request("/api/v1/pods")

    assert exc_info.value.method == "GET"
    assert exc_info.value.path == "/api/v1/pods"
    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "denied"


def test_service_account_context_disables_only_strict_x509(monkeypatch) -> None:
    """Retain certificate verification flags other than strict legacy-CA rejection."""

    context = _Context()
    requested_ca_files: list[str] = []

    def fake_create_default_context(*, cafile: str) -> _Context:
        requested_ca_files.append(cafile)
        return context

    monkeypatch.setattr(k8s_service_account.ssl, "VERIFY_X509_STRICT", 0b010)
    monkeypatch.setattr(
        k8s_service_account.ssl,
        "create_default_context",
        fake_create_default_context,
    )

    result = k8s_service_account.build_service_account_ssl_context(Path("cluster-ca.crt"))

    assert result is context
    assert requested_ca_files == ["cluster-ca.crt"]
    assert context.verify_flags == 0b101


def test_service_account_context_supports_pre_strict_python(monkeypatch) -> None:
    """Leave verification flags unchanged when Python lacks the strict flag."""

    context = _Context()
    monkeypatch.delattr(k8s_service_account.ssl, "VERIFY_X509_STRICT", raising=False)
    monkeypatch.setattr(
        k8s_service_account.ssl,
        "create_default_context",
        lambda *, cafile: context,
    )

    assert k8s_service_account.build_service_account_ssl_context() is context
    assert context.verify_flags == 0b111


def test_urllib3_adapter_is_scoped_to_service_account_ca(monkeypatch) -> None:
    """Leave unrelated urllib3 clients strict while adapting the Kubernetes CA context."""
    calls: list[dict[str, object]] = []
    context = _Context()

    def fake_init(
        _pool_manager: urllib3.PoolManager,
        *_args: object,
        **kwargs: object,
    ) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(urllib3.PoolManager, "__init__", fake_init)
    monkeypatch.setattr(
        k8s_service_account,
        "build_service_account_ssl_context",
        lambda ca_path: context,
    )

    assert k8s_service_account.install_urllib3_service_account_ssl_context("cluster-ca.crt")
    manager = object.__new__(urllib3.PoolManager)
    urllib3.PoolManager.__init__(manager, ca_certs="cluster-ca.crt")
    urllib3.PoolManager.__init__(manager, ca_certs="public-ca.crt")

    assert calls == [
        {"ca_certs": "cluster-ca.crt", "ssl_context": context},
        {"ca_certs": "public-ca.crt"},
    ]
    assert not k8s_service_account.install_urllib3_service_account_ssl_context(
        "cluster-ca.crt"
    )
