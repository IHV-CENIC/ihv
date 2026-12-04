import json
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
import yaml


def get(kind, name, namespace):
    return json.loads(
        subprocess.check_output(
            ["kubectl", "get", kind, name, "-n", namespace, "-o", "json"], text=True
        )
    )


for path, name, ns in [
    (
        "sensors/thingsboard/k8s/native/07-backup.yaml",
        "thingsboard-native-postgres-backup",
        "nrp-thingsboard",
    ),
    ("ingestion/dagster/k8s/dagster.yaml", "map-dagster-run-pod-health", "ihv-cenic"),
    (
        "yolo/k8s/cvat-import-worker-autoscaler.yaml",
        "cvat-import-worker-autoscaler",
        "ihv-cenic",
    ),
]:
    source = next(
        d
        for d in yaml.safe_load_all(Path(path).read_text())
        if d and d.get("kind") == "CronJob" and d["metadata"]["name"] == name
    )
    live = get("cronjob", name, ns)

    def pod(d):
        """Read the CronJob Pod specification."""
        return d["spec"]["jobTemplate"]["spec"]["template"]["spec"]

    assert pod(live)["affinity"] == pod(source)["affinity"], name
    print(name, "affinity verified; last success:", live["status"].get("lastSuccessfulTime"))
cluster = get("cluster", "thingsboard-native-postgres", "nrp-thingsboard")
assert cluster["status"]["readyInstances"] == 3
assert cluster["spec"]["resources"]["requests"]["cpu"] == "1000m"
assert cluster["spec"]["resources"]["limits"]["cpu"] == "1000m"
assert get("job", "nodeodm-a5789c77", "ihv-cenic")["spec"]["suspend"]
q = 'ALERTS{alertstate="firing",namespace=~"(ihv-cenic|nrp-thingsboard)",team="ihv"}'
data = json.load(
    urllib.request.urlopen(
        "https://prometheus.nrp-nautilus.io/api/v1/query?"
        + urllib.parse.urlencode({"query": q})
    )
)
Path("tmp/alerts-20260910/final-alerts.json").write_text(json.dumps(data, indent=2) + "\n")
print(
    "Firing alerts:",
    [
        (r["metric"]["alertname"], r["metric"].get("pod", r["metric"].get("cronjob")))
        for r in data["data"]["result"]
    ],
)
# PurpleAir is a Deployment, not a CronJob.
purpleair = get("deployment", "ihv-purpleair-sync", "ihv-cenic")
purpleair_source = next(
    d
    for d in yaml.safe_load_all(Path("sensors/purpleair/k8s/purpleair-sync.yaml").read_text())
    if d and d.get("kind") == "Deployment"
)
assert (
    purpleair["spec"]["template"]["spec"]["affinity"]
    == purpleair_source["spec"]["template"]["spec"]["affinity"]
), "ihv-purpleair-sync"
print("ihv-purpleair-sync affinity verified")
print("PostgreSQL replicas healthy; legacy NodeODM Job suspended.")
