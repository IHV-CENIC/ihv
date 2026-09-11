import json
import urllib.request
import urllib.parse
from pathlib import Path

base = "https://prometheus.nrp-nautilus.io/api/v1/"


def get(path, params=None):
    with urllib.request.urlopen(
        base + path + ("?" + urllib.parse.urlencode(params) if params else ""), timeout=40
    ) as r:
        return json.load(r)["data"]


data = get("rules")
groups = [
    g
    for g in data["groups"]
    if g["name"] in ["ihv-pod-resource-utilization", "ihv-thingsboard-influxdb.resources"]
]
report = []
for g in groups:
    report.append(
        {
            "group": g["name"],
            "lastEvaluation": g.get("lastEvaluation"),
            "rules": [
                {
                    "name": r["name"],
                    "health": r.get("health"),
                    "error": r.get("lastError"),
                    "state": r.get("state"),
                    "alerts": r.get("alerts", []),
                }
                for r in g["rules"]
            ],
        }
    )
Path("tmp/ihv-util-alerts-20260909/live-rules.json").write_text(json.dumps(report, indent=2))
for g in report:
    print(
        g["group"],
        g["lastEvaluation"],
        len(g["rules"]),
        "rules",
        [
            (r["name"], r["health"], r["error"])
            for r in g["rules"]
            if r["health"] != "ok" or r["error"]
        ],
    )
for q in [
    "count by(namespace)(ihv:pod_running:bool)",
    "count by(namespace)(ihv:pod_memory_eligible:bytes)",
    "count by(namespace)(ihv:pod_cpu_eligible:cores)",
    "count by(namespace)(ihv:pod_memory_request_use:ratio)",
    'ALERTS{team="ihv",alertname=~"IHVPod.*",alertstate="pending"}',
]:
    result = get("query", {"query": q})["result"]
    print(q, json.dumps(result))
assert len(groups) == 2, "Expected both rule groups"
assert all(r["health"] == "ok" and not r["error"] for g in report for r in g["rules"]), (
    "Rule evaluation error"
)
