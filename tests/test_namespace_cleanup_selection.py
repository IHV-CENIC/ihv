"""Exercise cleanup selection and guards through local Kubernetes API fakes."""

import contextlib
import io
from types import SimpleNamespace as NS
from typing import Any

import pytest
from kubernetes.client.exceptions import ApiException

from k8s.diagnostics.namespace_cleanup.resource_selection import cleanup_remaining_resources


def run_selection(scenario: str, *, reread: bool = False) -> dict[str, Any]:
    """Run one local resource-selection scenario and capture observable calls."""
    calls = []

    def obj(name, kind):
        """Create an eligible Kubernetes resource for the selected scenario."""
        return NS(
            kind=kind,
            metadata=NS(
                name=name,
                namespace="ns",
                uid="uid",
                resource_version="rv",
                owner_references=[],
            ),
            spec=NS(
                selector={
                    "job-name": "viewer-job"
                    if name.startswith("nerfstudio-viewer-")
                    else "nodeodm-a5789c77"
                },
                replicas=0,
                template=NS(metadata=NS(labels={"app": "nodeodm"})),
                persistent_volume_claim_retention_policy=NS(when_deleted="Retain"),
            ),
            status=NS(replicas=None),
        )

    class API:
        def list_namespaced_service(self, ns):
            calls.append(["list-services", ns])
            return NS(items=[obj("other", "Service"), obj("nerfstudio-viewer-1", "Service")])

        def read_namespaced_service(self, name, ns):
            calls.append(["read-service", name, ns])
            o = obj(name, "Service")
            if scenario == "wrong-selector" and name == "nodeodm-service":
                o.spec.selector = {"app": "wrong"}
            if scenario == "owned-viewer" and name.startswith("nerfstudio-viewer-"):
                o.metadata.owner_references = ["owner"]
            return o

        def list_namespaced_pod(self, ns, *, label_selector):
            calls.append(["list-pods", ns, label_selector])
            return NS(items=["pod"] if scenario == "active-pods" else [])

        def read_namespaced_job(self, name, ns):
            calls.append(["read-job", name, ns])
            if scenario == "existing-job":
                return obj(name, "Job")
            raise ApiException(status=403 if scenario == "job-read-error" else 404)

        def read_namespaced_deployment(self, name, ns):
            calls.append(["read-deployment", name, ns])
            o = obj(name, "Deployment")
            o.spec.selector = NS(match_labels={"app": name})
            if name != "nodeodm":
                if scenario == "replicas":
                    o.spec.replicas = 1
                if scenario == "owned-deployment":
                    o.metadata.owner_references = ["owner"]
            return o

        def read_namespaced_stateful_set(self, name, ns):
            calls.append(["read-statefulset", name, ns])
            o = obj(name, "StatefulSet")
            if scenario == "delete-volumes":
                o.spec.persistent_volume_claim_retention_policy.when_deleted = "Delete"
            return o

        def patch_namespaced_service(self, name, ns, *, body):
            calls.append(["patch-service", name, ns, body])

        def delete_namespaced_service(self, *a, **kw):
            pass

        def delete_namespaced_deployment(self, *a, **kw):
            pass

        def delete_namespaced_stateful_set(self, *a, **kw):
            pass

    class Journal:
        action_count = 0

        def save(self, o):
            calls.append(["snapshot", o.kind, o.metadata.name])

        def remove(self, o, fn):
            calls.append(["remove", o.kind, o.metadata.name, fn.__name__])
            self.action_count += 1

        def record(self, event):
            calls.append(["record", event])
            self.action_count += 1

    api = API()
    journal = Journal()
    buf = io.StringIO()
    error = None
    try:
        with contextlib.redirect_stdout(buf):
            cleanup_remaining_resources(api, api, api, journal, reread_viewer_services=reread)
    except Exception as e:
        error = [type(e).__name__, str(e)]
    return {
        "calls": calls,
        "count": journal.action_count,
        "stdout": buf.getvalue(),
        "error": error,
    }


@pytest.mark.parametrize("reread", [False, True])
def test_selection_preserves_resource_order_and_service_patch(reread: bool) -> None:
    """Select exact retired resources and retain the guarded service-patch payload."""

    result = run_selection("success", reread=reread)
    assert result["error"] is None
    assert result["stdout"] == ""
    assert result["count"] == 16
    assert [call[1:] for call in result["calls"] if call[0] == "remove"] == [
        ["Service", "nerfstudio-viewer-1", "delete_namespaced_service"],
        *[
            ["Deployment", name, "delete_namespaced_deployment"]
            for name in [
                "kafka",
                "redis",
                "tb-coap-transport",
                "tb-core1",
                "tb-http-transport",
                "tb-mqtt-transport",
                "zookeeper",
            ]
        ],
        *[
            ["StatefulSet", name, "delete_namespaced_stateful_set"]
            for name in ["thingsboard-native-valkey", "thingsboard-pg-postgresql"]
        ],
        *[
            ["Service", name, "delete_namespaced_service"]
            for name in [
                "tb-coap-transport",
                "tb-core",
                "tb-http-transport",
                "tb-mqtt-transport",
                "thingsboard-pg-postgresql",
            ]
        ],
    ]
    patch = [call for call in result["calls"] if call[0] == "patch-service"]
    assert patch == [
        [
            "patch-service",
            "nodeodm-service",
            "ihv-cenic",
            [
                {"op": "test", "path": "/metadata/resourceVersion", "value": "rv"},
                {"op": "replace", "path": "/spec/selector", "value": {"app": "nodeodm"}},
                {"op": "replace", "path": "/spec/ports/0/targetPort", "value": "http"},
            ],
        ]
    ]
    actions = [call[0] for call in result["calls"]]
    assert actions.index("snapshot") < actions.index("patch-service") < actions.index("record")
    rereads = [
        call for call in result["calls"] if call[:2] == ["read-service", "nerfstudio-viewer-1"]
    ]
    assert len(rereads) == int(reread)


@pytest.mark.parametrize(
    ("scenario", "error", "completed"),
    [
        ("active-pods", "AssertionError", 0),
        ("existing-job", "RuntimeError", 0),
        ("job-read-error", "ApiException", 0),
        ("wrong-selector", "AssertionError", 1),
        ("replicas", "AssertionError", 2),
        ("owned-deployment", "AssertionError", 2),
        ("delete-volumes", "AssertionError", 9),
    ],
)
@pytest.mark.parametrize("reread", [False, True])
def test_selection_stops_at_failed_guard(
    scenario: str, error: str, completed: int, reread: bool
) -> None:
    """Refuse the first ineligible resource while retaining earlier completed actions."""

    result = run_selection(scenario, reread=reread)
    assert result["error"][0] == error
    assert result["count"] == completed
    assert result["stdout"] == ""


def test_resumed_viewer_guard_uses_fresh_service() -> None:
    """The resumed path rejects ownership that appears on its fresh service read."""

    resumed = run_selection("owned-viewer", reread=True)
    assert resumed["error"][0] == "AssertionError"
    assert resumed["count"] == 0
    initial = run_selection("owned-viewer", reread=False)
    assert initial["error"] is None
    assert initial["count"] == 16
