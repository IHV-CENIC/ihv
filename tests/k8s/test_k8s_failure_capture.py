"""Tests for workload and Job failure capture: selected resources, dependents, and Pods."""

from __future__ import annotations

import json

import pytest

from k8s.failure_logging import k8s_failure_capture
from k8s.runtime import k8s_service_account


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
