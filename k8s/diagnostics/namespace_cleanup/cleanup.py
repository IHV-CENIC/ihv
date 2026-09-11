import json
from pathlib import Path
from kubernetes import client
from kubernetes.client.exceptions import ApiException

cfg = client.Configuration()
cfg.host = "http://127.0.0.1:18091"
client.Configuration.set_default(cfg)
c = client.CoreV1Api()
a = client.AppsV1Api()
b = client.BatchV1Api()
api = client.ApiClient()
out = Path("tmp/namespace-cleanup-20260910")
events = []


def save(obj):
    p = out / (
        obj.metadata.namespace + "-" + obj.kind.lower() + "-" + obj.metadata.name + ".json"
    )
    p.write_text(json.dumps(api.sanitize_for_serialization(obj), indent=2))
    p.chmod(0o600)


def remove(obj, fn):
    save(obj)
    m = obj.metadata
    fn(
        m.name,
        m.namespace,
        body=client.V1DeleteOptions(
            preconditions=client.V1Preconditions(
                uid=m.uid, resource_version=m.resource_version
            ),
            propagation_policy="Background",
        ),
    )
    e = {
        "namespace": m.namespace,
        "kind": obj.kind,
        "name": m.name,
        "uid": m.uid,
        "action": "deleted",
    }
    events.append(e)
    (out / "actions.json").write_text(json.dumps(events, indent=2))
    print(e, flush=True)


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
    remove(p, c.delete_namespaced_pod)
j = b.read_namespaced_job("nodeodm-a5789c77", ns)
assert (
    j.spec.suspend
    and not j.status.active
    and not c.list_namespaced_pod(ns, label_selector="job-name=" + j.metadata.name).items
)
remove(j, b.delete_namespaced_job)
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
    remove(s, c.delete_namespaced_service)
s = c.read_namespaced_service("nodeodm-service", ns)
save(s)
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
events.append(
    {
        "namespace": ns,
        "kind": "Service",
        "name": s.metadata.name,
        "action": "selector and targetPort repaired",
    }
)
(out / "actions.json").write_text(json.dumps(events, indent=2))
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
    remove(d, a.delete_namespaced_deployment)
for n in ["thingsboard-native-valkey", "thingsboard-pg-postgresql"]:
    d = a.read_namespaced_stateful_set(n, ns)
    assert d.spec.replicas == 0 and not d.status.replicas and not d.metadata.owner_references
    assert d.spec.persistent_volume_claim_retention_policy.when_deleted == "Retain"
    remove(d, a.delete_namespaced_stateful_set)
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
    remove(s, c.delete_namespaced_service)
print("DONE", len(events), flush=True)
