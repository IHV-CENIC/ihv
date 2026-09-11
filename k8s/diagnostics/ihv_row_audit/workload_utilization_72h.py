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
results = {}
for resource, expr in [("memory", mem), ("cpu", cpu)]:
    limit = (
        "max by(namespace,pod,container)(kube_pod_container_resource_limits{"
        + ns
        + ',resource="'
        + resource
        + '"})'
    )
    ratio = "(" + expr + " / (" + limit + " > 0))"
    for stat, fn in [
        ("average", "avg_over_time"),
        ("peak", "max_over_time"),
        ("samples", "count_over_time"),
    ]:
        q = f"{fn}({ratio}[72h:5m])"
        with urlopen(
            "https://prometheus.nrp-nautilus.io/api/v1/query?" + urlencode({"query": q}),
            timeout=50,
        ) as r:
            results[resource + "_" + stat] = json.load(r)["data"]["result"]
    q = "sum_over_time((" + ratio + " >= bool 0.70)[72h:5m])"
    with urlopen(
        "https://prometheus.nrp-nautilus.io/api/v1/query?" + urlencode({"query": q}),
        timeout=50,
    ) as r:
        results[resource + "_high_samples"] = json.load(r)["data"]["result"]
with open("tmp/ihv-row-audit-20260909/workload-utilization-72h.json", "w") as f:
    json.dump(results, f)
rows: dict[tuple[str, ...], dict[str, Any]] = {}
for key, ss in results.items():
    for s in ss:
        k = tuple(s["metric"].get(x, "") for x in ["namespace", "pod", "container"])
        rows.setdefault(k, {})[key] = float(s["value"][1])
for resource in ["memory", "cpu"]:
    print(resource.upper(), "high utilization or top average; units percent / hours sampled")
    selected = sorted(
        rows.items(), key=lambda kv: kv[1].get(resource + "_average", 0), reverse=True
    )
    count = 0
    for k, v in selected:
        avg = v.get(resource + "_average", 0)
        peak = v.get(resource + "_peak", 0)
        samples = v.get(resource + "_samples", 0)
        if samples < 12:
            continue
        if count >= 12 and peak < 0.7:
            continue
        print(
            "/".join(k),
            "avg",
            round(avg * 100, 1),
            "peak",
            round(peak * 100, 1),
            "observed_h",
            round(samples / 12, 1),
            "above70_h",
            round(v.get(resource + "_high_samples", 0) / 12, 1),
        )
        count += 1
