import json
import urllib.parse
import urllib.request

qs = {
    "allocated": (
        'kube_pod_container_resource_limits{namespace=~"ihv-cenic|nrp-thingsboard",resourc'
        'e=~".*gpu.*"} > 0'
    ),
    "historical_allocated": (
        'max_over_time(kube_pod_container_resource_limits{namespace=~"ihv-cenic|nrp-things'
        'board",resource=~".*gpu.*"}[72h]) > 0'
    ),
    "gpu": 'avg_over_time(DCGM_FI_DEV_GPU_UTIL{namespace=~"ihv-cenic|nrp-thingsboard"}[72h])',
}
out = {}
for k, q in qs.items():
    with urllib.request.urlopen(
        "https://prometheus.nrp-nautilus.io/api/v1/query?"
        + urllib.parse.urlencode({"query": q}),
        timeout=40,
    ) as r:
        out[k] = json.load(r)["data"]["result"]
print(json.dumps(out, indent=2))
json.dump(out, open("tmp/ihv-rightsize-20260909/gpu.json", "w"))
