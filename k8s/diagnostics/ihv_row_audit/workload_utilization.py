from typing import Any
import json
from urllib.parse import urlencode
from urllib.request import urlopen

ns = 'namespace=~"ihv-cenic|nrp-thingsboard"'
mem = (
    "max by(namespace,pod,container)(container_memory_working_set_bytes{"
    + ns
    + ',container!="",image!=""})'
)
cpu = (
    "sum by(namespace,pod,container)(rate(container_cpu_usage_seconds_total{"
    + ns
    + ',container!="",image!=""}[5m]))'
)
queries = {}
for resource, expr in [("memory", mem), ("cpu", cpu)]:
    limit = (
        "max by(namespace,pod,container)(kube_pod_container_resource_limits{"
        + ns
        + ',resource="'
        + resource
        + '"})'
    )
    queries[resource + "_limit"] = limit
    queries[resource + "_current"] = expr
    queries[resource + "_hour"] = "avg_over_time((" + expr + ")[1h:1m])"
    queries[resource + "_ratio_hour"] = (
        "avg_over_time((" + expr + " / (" + limit + " > 0))[1h:1m])"
    )
queries["alerts"] = "ALERTS{" + ns + ',alertstate="firing",team="ihv"}'
results = {}
for name, q in queries.items():
    with urlopen(
        "https://prometheus.nrp-nautilus.io/api/v1/query?" + urlencode({"query": q}),
        timeout=25,
    ) as r:
        data = json.load(r)
    results[name] = data["data"]["result"]
with open("tmp/ihv-row-audit-20260909/workload-utilization.json", "w") as f:
    json.dump(results, f)
records: dict[tuple[str, ...], dict[str, Any]] = {}
for name, series in results.items():
    if name == "alerts":
        continue
    for s in series:
        k = tuple(s["metric"].get(x, "") for x in ("namespace", "pod", "container"))
        records.setdefault(k, {})[name] = float(s["value"][1])
for resource in ("memory", "cpu"):
    print(resource.upper(), "top hour utilization (limit)")
    rows = sorted(
        records.items(),
        key=lambda item: item[1].get(resource + "_ratio_hour", -1),
        reverse=True,
    )
    for k, r in rows[:14]:
        unit = 1073741824 if resource == "memory" else 1
        print(
            "/".join(k),
            "hour_pct",
            round(100 * r.get(resource + "_ratio_hour", 0), 1),
            "current",
            round(r.get(resource + "_current", 0) / unit, 3),
            "hour",
            round(r.get(resource + "_hour", 0) / unit, 3),
            "limit",
            round(r.get(resource + "_limit", 0) / unit, 3),
        )
print("ALERTS", json.dumps(results["alerts"]))
