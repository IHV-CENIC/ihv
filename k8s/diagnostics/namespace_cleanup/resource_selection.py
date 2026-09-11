"""Shared resource guards and request order for the retained namespace cleanup."""

from __future__ import annotations

from typing import Any
from kubernetes.client.exceptions import ApiException

from k8s.diagnostics.namespace_cleanup.cleanup_journal import CleanupJournal


def cleanup_remaining_resources(
    core: Any,
    apps: Any,
    batch: Any,
    journal: CleanupJournal,
    *,
    reread_viewer_services: bool,
) -> None:
    """Remove orphaned viewers, repair NodeODM, and remove retired ThingsBoard resources.

    Args:
        core: Configured Kubernetes core API.
        apps: Configured Kubernetes apps API.
        batch: Configured Kubernetes batch API.
        journal: Snapshot and completed-action owner for this run.
        reread_viewer_services: Refresh each selected viewer from the API before
            its guards, as required by the resumed cleanup procedure.
    """

    ns = "ihv-cenic"
    for s in core.list_namespaced_service(ns).items:
        if not s.metadata.name.startswith("nerfstudio-viewer-"):
            continue
        if reread_viewer_services:
            s = core.read_namespaced_service(s.metadata.name, ns)
        n = s.spec.selector["job-name"]
        assert not core.list_namespaced_pod(ns, label_selector="job-name=" + n).items
        try:
            batch.read_namespaced_job(n, ns)
        except ApiException as e:
            if e.status != 404:
                raise
        else:
            raise RuntimeError("Viewer Job still exists")
        assert not s.metadata.owner_references
        journal.remove(s, core.delete_namespaced_service)
    s = core.read_namespaced_service("nodeodm-service", ns)
    journal.save(s)
    d = apps.read_namespaced_deployment("nodeodm", ns)
    assert d.spec.template.metadata.labels.get("app") == "nodeodm"
    assert s.spec.selector == {"job-name": "nodeodm-a5789c77"}
    core.patch_namespaced_service(
        s.metadata.name,
        ns,
        body=[
            {
                "op": "test",
                "path": "/metadata/resourceVersion",
                "value": s.metadata.resource_version,
            },
            {"op": "replace", "path": "/spec/selector", "value": {"app": "nodeodm"}},
            {"op": "replace", "path": "/spec/ports/0/targetPort", "value": "http"},
        ],
    )
    journal.record(
        {
            "namespace": ns,
            "kind": "Service",
            "name": s.metadata.name,
            "action": "selector and targetPort repaired",
        }
    )
    ns = "nrp-thingsboard"
    for n in [
        "kafka",
        "redis",
        "tb-coap-transport",
        "tb-core1",
        "tb-http-transport",
        "tb-mqtt-transport",
        "zookeeper",
    ]:
        d = apps.read_namespaced_deployment(n, ns)
        assert (
            d.spec.replicas == 0
            and (not d.status.replicas)
            and (not d.metadata.owner_references)
        )
        sel = ",".join((k + "=" + v for k, v in d.spec.selector.match_labels.items()))
        assert not core.list_namespaced_pod(ns, label_selector=sel).items
        journal.remove(d, apps.delete_namespaced_deployment)
    for n in ["thingsboard-native-valkey", "thingsboard-pg-postgresql"]:
        d = apps.read_namespaced_stateful_set(n, ns)
        assert (
            d.spec.replicas == 0
            and (not d.status.replicas)
            and (not d.metadata.owner_references)
        )
        assert d.spec.persistent_volume_claim_retention_policy.when_deleted == "Retain"
        journal.remove(d, apps.delete_namespaced_stateful_set)
    for n in [
        "tb-coap-transport",
        "tb-core",
        "tb-http-transport",
        "tb-mqtt-transport",
        "thingsboard-pg-postgresql",
    ]:
        s = core.read_namespaced_service(n, ns)
        sel = ",".join((k + "=" + v for k, v in s.spec.selector.items()))
        assert not core.list_namespaced_pod(ns, label_selector=sel).items
        journal.remove(s, core.delete_namespaced_service)
