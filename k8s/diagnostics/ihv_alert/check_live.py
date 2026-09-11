import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
import yaml

manifest = Path("k8s/monitoring/thingsboard-influxdb-alerts.yaml")
rule_set = next(
    d for d in yaml.safe_load_all(manifest.read_text()) if d["kind"] == "PrometheusRule"
)
rules = {
    r.get("record", r.get("alert")): r for g in rule_set["spec"]["groups"] for r in g["rules"]
}
queries = {
    "adjusted_memory_ratio": rules[
        "ihv_nrp_thingsboard:timescaledb_memory_without_active_file:ratio"
    ]["expr"],
    "working_set_ratio": (
        'ihv_nrp_thingsboard:container_memory_limit_utilization:ratio{pod="thingsboard-tim'
        'escaledb-0",container="postgres"}'
    ),
    "target_alerts": (
        'ALERTS{namespace="nrp-thingsboard",alertname=~"IHVWorkloadMemoryWarning|IHVChirpS'
        'tackArchiveDeadmanStale"}'
    ),
    "deadman_age": (
        'ihv:cronjob_last_success_age_seconds:max{cronjob="ihv-chirpstack-archive-deadman"}'
    ),
}
for when in ("2026-09-09T09:39:24Z", None):
    for name, query in queries.items():
        if when and name not in ("adjusted_memory_ratio", "working_set_ratio"):
            continue
        params = {"query": query}
        if when:
            params["time"] = when
        with urlopen(
            "https://prometheus.nrp-nautilus.io/api/v1/query?" + urlencode(params), timeout=20
        ) as response:
            data = json.load(response)
        assert data["status"] == "success", data
        print(when or "current", name, json.dumps(data["data"]["result"]))
