import json
import collections
import datetime
from pathlib import Path
from kubernetes import client

cfg = client.Configuration()
cfg.host = "http://127.0.0.1:18091"
client.Configuration.set_default(cfg)
c = client.CoreV1Api()
a = client.AppsV1Api()
b = client.BatchV1Api()
out = Path("tmp/namespace-cleanup-20260910")
for ns, raw, anc in [
    ("ihv-cenic", "/tmp/ihv-cenic-audit.json", "cenic"),
    ("nrp-thingsboard", "/tmp/ihv-nrp-audit.json", "nrp"),
]:
    items = json.load(open(raw))["items"]
    extra = json.load(open(out / f"{anc}-ancillary.json"))["items"]
    jobs = [x for x in items if x["kind"] == "Job"]
    now = datetime.datetime.now(datetime.timezone.utc)
    groups: collections.Counter[tuple[str, str, int | None]] = collections.Counter()
    expired = []
    for j in jobs:
        n = j["metadata"]["name"]
        g = (
            "dagster-step"
            if n.startswith("dagster-step-")
            else "dagster-run"
            if n.startswith("dagster-run-")
            else "other"
        )
        cond = [
            x["type"]
            for x in j.get("status", {}).get("conditions", [])
            if x.get("status") == "True"
        ]
        groups[(g, ",".join(cond), j["spec"].get("ttlSecondsAfterFinished"))] += 1
        end = next(
            (
                x.get("lastTransitionTime")
                for x in j.get("status", {}).get("conditions", [])
                if x["type"] in ("Complete", "Failed") and x["status"] == "True"
            ),
            None,
        )
        if (
            end
            and j["spec"].get("ttlSecondsAfterFinished") is not None
            and (
                now - datetime.datetime.fromisoformat(end.replace("Z", "+00:00"))
            ).total_seconds()
            > j["spec"]["ttlSecondsAfterFinished"]
        ):
            expired.append(n)
    print(ns, "job_groups", dict(groups), "expired", expired)
    pods = [x for x in items if x["kind"] == "Pod"]
    controllers = [
        x for x in items if x["kind"] in ("Deployment", "StatefulSet", "Job", "CronJob")
    ]
    for svc in [x for x in extra if x["kind"] == "Service"]:
        sel = svc["spec"].get("selector", {})
        n = svc["metadata"]["name"]
        if n.startswith("nerfstudio-viewer-") or n == "nodeodm-service":
            live = c.read_namespaced_service(n, ns)
            assert live.spec is not None and live.metadata is not None
            eps = (
                c.list_namespaced_endpoint_slice(
                    ns, label_selector="kubernetes.io/service-name=" + n
                )
                if False
                else client.DiscoveryV1Api().list_namespaced_endpoint_slice(
                    ns, label_selector="kubernetes.io/service-name=" + n
                )
            )
            print(
                "CANDIDATE SERVICE",
                n,
                "selector",
                live.spec.selector,
                "type",
                live.spec.type,
                "owners",
                live.metadata.owner_references,
                "endpoints",
                [
                    (e.addresses, e.conditions.ready if e.conditions is not None else None)
                    for s in eps.items
                    for e in (s.endpoints or [])
                ],
            )
    for d in controllers:
        if d["kind"] in ("Deployment", "StatefulSet") and d["spec"].get("replicas", 1) == 0:
            print(
                "ZERO",
                d["kind"],
                d["metadata"]["name"],
                "helm",
                d["metadata"].get("annotations", {}).get("meta.helm.sh/release-name"),
                "retention",
                d["spec"].get("persistentVolumeClaimRetentionPolicy"),
            )
    if ns == "nrp-thingsboard":
        p = c.read_namespaced_pod("thingsboard-native-gateway-55b4cbc68b-xdlvv", ns)
        assert p.metadata is not None and p.spec is not None
        print(
            "STUCK",
            p.metadata.deletion_timestamp,
            p.metadata.finalizers,
            p.spec.node_name,
            "volumes",
            [(v.name, bool(v.persistent_volume_claim)) for v in (p.spec.volumes or [])],
        )
        d = a.read_namespaced_deployment("thingsboard-native-gateway", ns)
        assert d.status is not None
        print("GATEWAY", d.spec.replicas, d.status.ready_replicas)
