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
out = Path("tmp/namespace-cleanup-20260910")
result = {}
read = {
    "Pod": c.read_namespaced_pod,
    "Service": c.read_namespaced_service,
    "Job": b.read_namespaced_job,
    "Deployment": a.read_namespaced_deployment,
    "StatefulSet": a.read_namespaced_stateful_set,
}
for e in json.loads((out / "actions.json").read_text()):
    if e["action"] != "deleted":
        continue
    try:
        read[e["kind"]](e["name"], e["namespace"])
    except ApiException as ex:
        assert ex.status == 404
    else:
        raise RuntimeError("Deletion incomplete: " + e["name"])
for ns, prefix, raw in [
    ("ihv-cenic", "cenic", "/tmp/ihv-cenic-audit.json"),
    ("nrp-thingsboard", "nrp", "/tmp/ihv-nrp-audit.json"),
]:
    before = json.loads((out / f"{prefix}-ancillary.json").read_text())["items"]
    old = {
        x["metadata"]["name"]: x["metadata"]["uid"]
        for x in before
        if x["kind"] == "PersistentVolumeClaim"
    }
    pvcs = c.list_namespaced_persistent_volume_claim(ns).items
    new = {x.metadata.name: x.metadata.uid for x in pvcs}
    assert old == new
    deps = a.list_namespaced_deployment(ns).items
    sts = a.list_namespaced_stateful_set(ns).items
    rs = a.list_namespaced_replica_set(ns).items
    pods = c.list_namespaced_pod(ns).items
    jobs = b.list_namespaced_job(ns).items
    result[ns] = {
        "pvcs_preserved": len(old),
        "deployments": len(deps),
        "statefulsets": len(sts),
        "replicasets": len(rs),
        "pods": len(pods),
        "jobs": len(jobs),
        "unready_controllers": [
            x.metadata.name
            for x in deps + sts
            if (x.spec.replicas or 0) > (x.status.ready_replicas or 0)
        ],
        "nonterminal_unready_pods": [
            x.metadata.name
            for x in pods
            if x.status.phase not in ("Succeeded", "Failed")
            and not x.metadata.deletion_timestamp
            and not any(
                z.type == "Ready" and z.status == "True" for z in (x.status.conditions or [])
            )
        ],
    }
    for e in [
        "cvat-import-worker-autoscaler-29817648",
        "cvat-import-worker-autoscaler-29817649",
        "dagster-run-abbc536c-3202-4b10-b416-5b7db8b796e4",
    ]:
        if ns == "ihv-cenic":
            print("TTL sample", e, "present", any(j.metadata.name == e for j in jobs))
s = c.read_namespaced_service("nodeodm-service", "ihv-cenic")
assert s.spec.selector == {"app": "nodeodm"} and s.spec.ports[0].target_port == "http"
result["nodeodm_service"] = {
    "selector": s.spec.selector,
    "targetPort": s.spec.ports[0].target_port,
}
print(json.dumps(result, indent=2))
(out / "verification.json").write_text(json.dumps(result, indent=2))
print(
    "IHV namespace names",
    [
        n.metadata.name
        for n in c.list_namespace().items
        if "ihv" in n.metadata.name or "thingsboard" in n.metadata.name
    ],
)
