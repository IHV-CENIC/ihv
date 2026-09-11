import json
import time
import datetime
from urllib.parse import urlencode
from urllib.request import urlopen

cases = [
    ("memory", "nrp-thingsboard", "influxdb-standby-0", "influxdb2"),
    ("cpu", "ihv-cenic", "cvat-clickhouse-shard0-0", "clickhouse"),
    ("memory", "ihv-cenic", "ihv-s3-to-cephfs-nightly-manual-permissions-0908-sdz8p", "sync"),
    ("cpu", "ihv-cenic", "ihv-s3-to-cephfs-nightly-manual-permissions-0908-sdz8p", "sync"),
]
end = int(time.time()) // 30 * 30
start = end - 72 * 3600
for resource, ns, pod, c in cases:
    labels = f'namespace="{ns}",pod="{pod}",container="{c}"'
    expr = (
        "max(container_memory_working_set_bytes{" + labels + ',image!=""})'
        if resource == "memory"
        else "sum(rate(container_cpu_usage_seconds_total{" + labels + ',image!=""}[5m]))'
    )
    limit = (
        "max(kube_pod_container_resource_limits{" + labels + ',resource="' + resource + '"})'
    )
    with urlopen(
        "https://prometheus.nrp-nautilus.io/api/v1/query_range?"
        + urlencode(dict(query=expr + "/" + limit, start=start, end=end, step=30)),
        timeout=40,
    ) as r:
        rs = json.load(r)["data"]["result"]
    vals = rs[0]["values"] if rs else []
    high = [(t, float(v)) for t, v in vals if float(v) >= 0.7]
    groups: list[list[tuple[float, float]]] = []
    for t, v in high:
        if not groups or t - groups[-1][-1][0] > 30:
            groups.append([])
        groups[-1].append((t, v))

    def stamp(t):
        return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat()

    print(
        resource,
        pod,
        "avg_pct",
        round(sum(float(v) for _, v in vals) / len(vals) * 100, 1),
        "peak_pct",
        round(max(float(v) for _, v in vals) * 100, 1),
        "minutes_above70",
        len(high) / 2,
        json.dumps(
            [
                {
                    "first_utc": stamp(g[0][0]),
                    "last_utc": stamp(g[-1][0]),
                    "minutes_approx": len(g) / 2,
                    "peak_pct": round(max(v for _, v in g) * 100, 1),
                }
                for g in groups
            ]
        ),
        flush=True,
    )
