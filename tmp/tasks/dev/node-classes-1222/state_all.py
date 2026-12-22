"""Read the current state of every node in the exclusion registry, for the class table.

Usage: python3 tmp/tasks/dev/node-classes-1222/state_all.py OUTPUT_JSON (from the repo root)

This is state_kubectl.py of the December 22 node review, for all registry nodes and process
exclusion hosts. It also records the GPU count, the GPU product, and the region. kubectl gives
the live snapshot. Prometheus gives not-Ready minutes in seven days at 5-minute steps, one node
per query.
"""

import json
import subprocess
import sys
import urllib.parse
import urllib.request

PROM = "https://prometheus.nrp-nautilus.io/api/v1/query"
REGISTRY = "k8s/config/cluster-node-exclusions.json"


def query(expr):
    """Return the result list of one instant query."""
    url = PROM + "?" + urllib.parse.urlencode({"query": expr})
    with urllib.request.urlopen(url, timeout=90) as resp:
        body = json.load(resp)
    if body.get("status") != "success":
        raise RuntimeError(body)
    return body["data"]["result"]


def live_row(item):
    """Return the kubectl facts of one node."""
    conditions = {c["type"]: c for c in item["status"].get("conditions", [])}
    ready = conditions.get("Ready", {})
    labels = item["metadata"].get("labels", {})
    return {
        "ready": ready.get("status"),
        "ready_since": ready.get("lastTransitionTime"),
        "problem_conditions": sorted(
            t for t, c in conditions.items() if t != "Ready" and c.get("status") == "True"
        ),
        "taints": sorted(
            "%s=%s:%s" % (t["key"], t.get("value", ""), t["effect"])
            for t in item["spec"].get("taints", [])
        ),
        "unschedulable": bool(item["spec"].get("unschedulable")),
        "gpus_allocatable": item["status"].get("allocatable", {}).get("nvidia.com/gpu", "0"),
        "gpu_product": labels.get("nvidia.com/gpu.product", ""),
        "region": labels.get("topology.kubernetes.io/region", ""),
    }


def main():
    """Write one row for each registry node."""
    out = sys.argv[1]
    registry = json.load(open(REGISTRY))
    nodes = set(registry["nodes"])
    for policy in registry.get("process_policies", {}).values():
        nodes |= {r["hostname"] for r in policy.get("exclusions", [])}
    live = json.loads(
        subprocess.run(
            ["kubectl", "--context", "nautilus", "get", "nodes", "-o", "json"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    )
    by_name = {item["metadata"]["name"]: item for item in live["items"]}
    state = {}
    for node in sorted(nodes):
        item = by_name.get(node)
        row = {"present": item is not None}
        if item:
            row.update(live_row(item))
        sel = 'node="%s",condition="Ready",status="true"' % node
        try:
            expr = "sum_over_time((max(kube_node_status_condition{%s}) == bool 0)[7d:5m])"
            result = query(expr % sel)
            row["not_ready_minutes_7d"] = 5 * float(result[0]["value"][1]) if result else None
            expr = "max_over_time(timestamp(max(kube_node_status_condition{%s}) == 0)[7d:5m])"
            result = query(expr % sel)
            row["last_not_ready_epoch"] = float(result[0]["value"][1]) if result else None
        except Exception as error:  # record the failure and keep the rest
            row["prometheus_error"] = str(error)
        state[node] = row
        print(node, json.dumps(row, sort_keys=True), flush=True)
    json.dump(
        {"nodes": state, "cluster_nodes": len(by_name)},
        open(out, "w"),
        indent=2,
        sort_keys=True,
    )


if __name__ == "__main__":
    main()
