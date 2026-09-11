import sys
from pathlib import Path
from kubernetes import client
from kubernetes.client.exceptions import ApiException

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from k8s.diagnostics.namespace_cleanup.cleanup_journal import CleanupJournal  # noqa: E402

cfg = client.Configuration()
cfg.host = "http://127.0.0.1:18091"
client.Configuration.set_default(cfg)
c = client.CoreV1Api()
a = client.AppsV1Api()
b = client.BatchV1Api()
out = Path("tmp/namespace-cleanup-20260910")
journal = CleanupJournal(client.ApiClient(), out, [])

ns = "ihv-cenic"
for n in [
    "cvat-gateway-smoke-ucsb-20260818",
    "cvat-sam3-image-check",
    "field-capture-runtime-smoke-20260818",
    "field-capture-runtime-smoke-proof",
    "sam3-jh-env-check",
    "sorter-runtime-smoke-20260818",
    "sorter-runtime-smoke-proof",
]:
    p = c.read_namespaced_pod(n, ns)
    assert p.status.phase == "Succeeded" and not p.metadata.owner_references
    journal.remove(p, c.delete_namespaced_pod)
j = b.read_namespaced_job("nodeodm-a5789c77", ns)
assert (
    j.spec.suspend
    and not j.status.active
    and not c.list_namespaced_pod(ns, label_selector="job-name=" + j.metadata.name).items
)
journal.remove(j, b.delete_namespaced_job)
for s in c.list_namespaced_service(ns).items:
    if not s.metadata.name.startswith("nerfstudio-viewer-"):
        continue
    n = s.spec.selector["job-name"]
    assert not c.list_namespaced_pod(ns, label_selector="job-name=" + n).items
    try:
        b.read_namespaced_job(n, ns)
    except ApiException as e:
        if e.status != 404:
            raise
    else:
        raise RuntimeError("Viewer Job still exists")
    assert not s.metadata.owner_references
    journal.remove(s, c.delete_namespaced_service)
s = c.read_namespaced_service("nodeodm-service", ns)
journal.save(s)
d = a.read_namespaced_deployment("nodeodm", ns)
assert d.spec.template.metadata.labels.get("app") == "nodeodm"
assert s.spec.selector == {"job-name": "nodeodm-a5789c77"}
c.patch_namespaced_service(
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
    d = a.read_namespaced_deployment(n, ns)
    assert d.spec.replicas == 0 and not d.status.replicas and not d.metadata.owner_references
    sel = ",".join(k + "=" + v for k, v in d.spec.selector.match_labels.items())
    assert not c.list_namespaced_pod(ns, label_selector=sel).items
    journal.remove(d, a.delete_namespaced_deployment)
for n in ["thingsboard-native-valkey", "thingsboard-pg-postgresql"]:
    d = a.read_namespaced_stateful_set(n, ns)
    assert d.spec.replicas == 0 and not d.status.replicas and not d.metadata.owner_references
    assert d.spec.persistent_volume_claim_retention_policy.when_deleted == "Retain"
    journal.remove(d, a.delete_namespaced_stateful_set)
for n in [
    "tb-coap-transport",
    "tb-core",
    "tb-http-transport",
    "tb-mqtt-transport",
    "thingsboard-pg-postgresql",
]:
    s = c.read_namespaced_service(n, ns)
    sel = ",".join(k + "=" + v for k, v in s.spec.selector.items())
    assert not c.list_namespaced_pod(ns, label_selector=sel).items
    journal.remove(s, c.delete_namespaced_service)
print("DONE", journal.action_count, flush=True)
