import json
from urllib.parse import urlencode
from urllib.request import urlopen

base = (
    '{namespace="nrp-thingsboard",pod="thingsboard-timescaledb-0",container="postgres",ima'
    'ge!=""}'
)
exprs = {
    "working_set_bytes": "max(container_memory_working_set_bytes" + base + ")",
    "usage_including_all_cache_bytes": "max(container_memory_usage_bytes" + base + ")",
    "active_file_cache_bytes": "max(container_memory_total_active_file_bytes" + base + ")",
    "cpu_cores": "sum(rate(container_cpu_usage_seconds_total" + base + "[5m]))",
}
for window in ("1h", "24h"):
    for name, expr in exprs.items():
        query = f"avg_over_time(({expr})[{window}:1m])"
        with urlopen(
            "https://prometheus.nrp-nautilus.io/api/v1/query?" + urlencode({"query": query}),
            timeout=20,
        ) as response:
            data = json.load(response)
        print(window, name, json.dumps(data["data"]["result"]))
