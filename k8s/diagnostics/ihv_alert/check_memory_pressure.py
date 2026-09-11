import json
from urllib.parse import urlencode
from urllib.request import urlopen

queries = {
    "pressure_metrics": (
        '{namespace="nrp-thingsboard",pod="thingsboard-timescaledb-0",container="postgres"'
        ',__name__=~"container_pressure_memory_.*"}'
    ),
    "reclaim_rate": (
        'rate(container_memory_failcnt{namespace="nrp-thingsboard",pod="thingsboard-timesc'
        'aledb-0",container="postgres"}[1h])'
    ),
}
for name, query in queries.items():
    with urlopen(
        "https://prometheus.nrp-nautilus.io/api/v1/query?" + urlencode({"query": query}),
        timeout=20,
    ) as r:
        result = json.load(r)
    print(name, json.dumps(result["data"]["result"]))
