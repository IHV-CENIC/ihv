import json
import urllib.request
import urllib.parse
import concurrent.futures

sel = (
    'namespace=~"ihv-cenic|nrp-thingsboard",pod=~"hub-.*|proxy-.*|qdrant-0|map-postgis-0|t'
    'hingsboard-timescaledb-0|influxdb-standby-0|ihv-s3-to-cephfs-nightly.*",container!=""'
    ',image!=""'
)
exprs = {
    "cpu": "sum by(namespace,pod,container)(rate(container_cpu_usage_seconds_total{"
    + sel
    + "}[5m]))",
    "memory": "max by(namespace,pod,container)(container_memory_working_set_bytes{"
    + sel
    + "})",
    "total_memory": "max by(namespace,pod,container)(container_memory_usage_bytes{"
    + sel
    + "})",
}


def fetch(item):
    k, q = item
    with urllib.request.urlopen(
        "https://prometheus.nrp-nautilus.io/api/v1/query?"
        + urllib.parse.urlencode({"query": q}),
        timeout=55,
    ) as r:
        return k, json.load(r)["data"]["result"]


qs = {
    k + "_" + s: f"{fn}(({e})[72h:1m])"
    for k, e in exprs.items()
    for s, fn in [("avg", "avg_over_time"), ("peak", "max_over_time")]
}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    out = dict(pool.map(fetch, qs.items()))
json.dump(out, open("tmp/ihv-rightsize-20260909/absolute.json", "w"))
rows: dict[str, dict[str, float]] = {}
for k, ss in out.items():
    for s in ss:
        rows.setdefault(s["metric"]["pod"] + "/" + s["metric"]["container"], {})[k] = round(
            float(s["value"][1]) / (1 if k.startswith("cpu") else 1024**3), 3
        )
for p, v in sorted(rows.items()):
    print(p, v)
