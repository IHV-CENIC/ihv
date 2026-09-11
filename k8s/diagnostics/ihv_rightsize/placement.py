import json
import urllib.request
import urllib.parse

for ns, pod in [("nrp-thingsboard", "influxdb-standby-0"), ("ihv-cenic", "hub-.*")]:
    q = f'last_over_time(kube_pod_info{{namespace="{ns}",pod=~"{pod}"}}[2h])'
    with urllib.request.urlopen(
        "https://prometheus.nrp-nautilus.io/api/v1/query?"
        + urllib.parse.urlencode({"query": q}),
        timeout=20,
    ) as r:
        print(
            [
                (s["metric"].get("pod"), s["metric"].get("node"), s["metric"].get("uid"))
                for s in json.load(r)["data"]["result"]
            ]
        )
