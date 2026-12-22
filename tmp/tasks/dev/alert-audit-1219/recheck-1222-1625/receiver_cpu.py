"""Print CPU use and CFS throttling of the six WAL-G receivers over the last 5 hours.

Run in a map-sensor-ingestion Pod: python3 - < receiver_cpu.py

On December 22 the two max_over_time subqueries returned no rows.
"""

import json
import urllib.parse
import urllib.request

BASE = "http://prometheus-k8s-0.prometheus-operated.monitoring.svc:9090/api/v1/query?"
SEL = 'namespace=~"ihv-cenic|nrp-thingsboard",pod=~".*walg-receiver.*",container="wal-receive"'
QUERIES = {
    "throttled_fraction_5h": (
        f"sum by (pod) (increase(container_cpu_cfs_throttled_periods_total{{{SEL}}}[5h]))"
        f" / sum by (pod) (increase(container_cpu_cfs_periods_total{{{SEL}}}[5h]))"
    ),
    "cpu_cores_avg_5h": f"sum by (pod) (rate(container_cpu_usage_seconds_total{{{SEL}}}[5h]))",
    "cpu_cores_max_1m_5h": (
        "max_over_time(sum by (pod) "
        f"(rate(container_cpu_usage_seconds_total{{{SEL}}}[1m]))[5h:1m])"
    ),
    "throttled_fraction_max_1m_5h": (
        "max_over_time((sum by (pod) "
        f"(rate(container_cpu_cfs_throttled_periods_total{{{SEL}}}[1m]))"
        f" / sum by (pod) (rate(container_cpu_cfs_periods_total{{{SEL}}}[1m])))[5h:1m])"
    ),
}
out = {}
for label, query in QUERIES.items():
    url = BASE + urllib.parse.urlencode({"query": query})
    for row in json.load(urllib.request.urlopen(url, timeout=60))["data"]["result"]:
        name = row["metric"]["pod"].split("-walg-receiver")[0]
        out.setdefault(name, {})[label] = round(float(row["value"][1]), 3)
for name in sorted(out):
    print(name, json.dumps(out[name], sort_keys=True))
