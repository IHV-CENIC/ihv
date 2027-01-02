"""The scale restart of a singleton workload, with the real client and a local API server."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

import pytest

from k8s.nodes import scale_restart_with_current_exclusions as module

from tests.support.kubernetes_api_server import LocalKubernetesApi, local_kubernetes_api

HUB = "/apis/apps/v1/namespaces/ns/deployments/hub"
REGISTRY = {"profiles": {"core-services": ["a.example", "b.example"]}}
CONSUMERS = [
    {"kind": "Deployment", "namespace": "ns", "name": "hub", "profiles": ["core-services"]}
]
TARGET = module.Target("ns", "deployment", "hub", "component=hub")
NOT_IN = (
    "/spec/template/spec/affinity/nodeAffinity/requiredDuringSchedulingIgnoredDuringExecution"
    "/nodeSelectorTerms/0/matchExpressions/0/values"
)


def _hub(hosts: list[str]) -> dict[str, Any]:
    term = {"key": "kubernetes.io/hostname", "operator": "NotIn", "values": hosts}
    affinity = {
        "nodeAffinity": {
            "requiredDuringSchedulingIgnoredDuringExecution": {
                "nodeSelectorTerms": [{"matchExpressions": [term]}]
            }
        }
    }
    return {
        "kind": "Deployment",
        "metadata": {"namespace": "ns", "name": "hub"},
        "spec": {
            "replicas": 1,
            "template": {"spec": {"affinity": affinity, "containers": [{"name": "hub"}]}},
        },
    }


def _pod(name: str, ready: bool) -> dict[str, Any]:
    return {
        "kind": "Pod",
        "metadata": {"namespace": "ns", "name": name, "labels": {"component": "hub"}},
        "status": {"conditions": [{"type": "Ready", "status": str(ready)}]},
    }


def _controller(api: LocalKubernetesApi, path: str, obj: dict[str, Any]) -> None:
    """Act as the Deployment controller: 0 replicas ends the Pods, 1 starts a ready one."""
    if path != HUB:
        return
    for pod in api.pods("ns"):
        del api.objects[f"/api/v1/namespaces/ns/pods/{pod['metadata']['name']}"]
    if obj["spec"]["replicas"] == 1:
        api.put("/api/v1/namespaces/ns/pods/hub-new", _pod("hub-new", ready=True))


def _api() -> LocalKubernetesApi:
    api = LocalKubernetesApi(on_write=_controller)
    api.put(HUB, _hub(["a.example"]))  # b.example joined the profile later
    api.put("/api/v1/namespaces/ns/pods/hub-old", _pod("hub-old", ready=True))
    return api


def test_the_restart_scales_to_zero_then_to_one_with_the_current_lists() -> None:
    """Scale to 0, wait, and scale to 1 with the hostname lists of the registry."""

    sleeps: list[float] = []
    with local_kubernetes_api(_api()) as (api, client):
        module.restart(
            client,
            TARGET,
            REGISTRY,
            CONSUMERS,
            detach_grace=300,
            timeout=900,
            sleep=sleeps.append,
            log=lambda _line: None,
        )

    hub = api.objects[HUB]
    assert hub["spec"]["replicas"] == 1
    term = hub["spec"]["template"]["spec"]["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"][0]
    assert term["values"] == ["a.example", "b.example"]
    patches = [(r.content_type, r.body) for r in api.requests if r.method == "PATCH"]
    assert patches[0] == ("application/merge-patch+json", {"spec": {"replicas": 0}})
    kind, ops = patches[1]
    assert kind == "application/json-patch+json"
    assert ops[0]["op"] == "test" and ops[0]["path"] == "/metadata/resourceVersion"
    assert {"op": "replace", "path": NOT_IN, "value": ["a.example", "b.example"]} in ops
    assert ops[-1] == {"op": "replace", "path": "/spec/replicas", "value": 1}
    assert 300 in sleeps


def test_a_change_after_the_read_refuses_the_scale_up_and_shows_the_whole_status() -> None:
    """Another writer between the read and the scale-up fails the resourceVersion test."""

    with (
        local_kubernetes_api(_api()) as (api, client),
        pytest.raises(module.RestartFailed) as raised,
    ):

        class OtherWriter:
            def request(self, path: str, **kwargs: Any) -> Any:
                body = client.request(path, **kwargs)
                if path == HUB and kwargs.get("method", "GET") == "GET":
                    api.put(HUB, dict(api.objects[HUB]))
                return body

        module.restart(
            OtherWriter(),
            TARGET,
            REGISTRY,
            CONSUMERS,
            detach_grace=300,
            timeout=900,
            sleep=lambda _seconds: None,
            log=lambda _line: None,
        )

    message = str(raised.value)
    assert message.startswith("scale deployment/hub to 1: HTTP 422")
    assert '"reason": "Invalid"' in message


def test_pods_that_never_end_time_out() -> None:
    """Stop with a timeout when the old Pods never end."""

    api = LocalKubernetesApi()
    api.put(HUB, _hub(["a.example", "b.example"]))
    api.put("/api/v1/namespaces/ns/pods/hub-old", _pod("hub-old", ready=True))
    now = [0.0]

    def sleep(seconds: float) -> None:
        now[0] += seconds

    with (
        local_kubernetes_api(api) as (_api, client),
        pytest.raises(module.RestartFailed) as raised,
    ):
        module.restart(
            client,
            TARGET,
            REGISTRY,
            CONSUMERS,
            detach_grace=300,
            timeout=60,
            sleep=sleep,
            clock=lambda: now[0],
            log=lambda _line: None,
        )

    assert (
        str(raised.value)
        == "Timed out after 60 s waiting for the Pods of component=hub to end."
    )


def test_main_reads_the_published_registry(tmp_path: Path, monkeypatch) -> None:
    """Read the published registry and consumer index from their gzip archives."""

    registry = tmp_path / "cluster-node-exclusions.json.gz"
    registry.write_bytes(gzip.compress(json.dumps(REGISTRY).encode()))
    consumers = tmp_path / "cluster-node-consumers.json.gz"
    consumers.write_bytes(gzip.compress(json.dumps({"consumers": CONSUMERS}).encode()))
    monkeypatch.setenv("POD_NAMESPACE", "ns")

    with local_kubernetes_api(_api()) as (api, client):
        code = module.main(
            [
                "deployment/hub",
                "--selector",
                "component=hub",
                "--detach-grace",
                "0",
                "--registry",
                str(registry),
                "--consumers",
                str(consumers),
            ],
            client=client,
        )

    assert code == 0
    assert api.objects[HUB]["spec"]["replicas"] == 1
