"""The local Kubernetes API refuses what the real API server refuses."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pytest

from k8s.runtime.k8s_service_account import KubernetesApiError

from tests.support.kubernetes_api_server import local_kubernetes_api

POD = "/api/v1/namespaces/ns/pods/p1"


def _raw(url: str, method: str, body: bytes, headers: dict[str, str]) -> tuple[int, dict]:
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        with error:
            return error.code, json.loads(error.read())


def test_a_body_in_the_urllib_default_type_gets_415() -> None:
    """The form type that urllib adds to a body is the fault of the January 2 eviction."""

    with local_kubernetes_api() as (api, client):
        api.put(POD, {"kind": "Pod", "metadata": {"name": "p1", "namespace": "ns"}})
        code, status = _raw(
            f"{client.base_url}{POD}/eviction",
            "POST",
            json.dumps({"kind": "Eviction"}).encode(),
            {"Authorization": "Bearer t"},
        )

    assert code == 415
    assert status["reason"] == "UnsupportedMediaType"
    assert POD in api.objects


def test_a_patch_without_a_patch_type_gets_415() -> None:
    """Refuse a PATCH whose body type is not a patch type, as the API server does."""

    with local_kubernetes_api() as (api, client):
        api.put(POD, {"kind": "Pod", "metadata": {"name": "p1", "namespace": "ns"}})
        with pytest.raises(KubernetesApiError) as raised:
            client.request(POD, method="PATCH", payload={"metadata": {"labels": {"a": "b"}}})

    assert raised.value.status_code == 415


def test_a_request_without_a_token_gets_401() -> None:
    """Refuse a request without a bearer token."""

    with local_kubernetes_api() as (_api, client):
        code, _status = _raw(f"{client.base_url}{POD}", "GET", b"", {})

    assert code == 401


def test_the_real_client_evicts_a_pod_and_a_failed_test_op_gets_422() -> None:
    """Evict through the real client, and refuse a JSON Patch whose test op fails."""

    with local_kubernetes_api() as (api, client):
        api.put(POD, {"kind": "Pod", "metadata": {"name": "p1", "namespace": "ns"}})
        with pytest.raises(KubernetesApiError) as raised:
            client.request(
                POD,
                method="PATCH",
                payload=[{"op": "test", "path": "/metadata/resourceVersion", "value": "0"}],
                content_type="application/json-patch+json",
            )
        client.request(
            f"{POD}/eviction",
            method="POST",
            payload={"apiVersion": "policy/v1", "kind": "Eviction"},
        )

    assert raised.value.status_code == 422
    assert POD not in api.objects
    assert api.requests[-1].content_type == "application/json"
