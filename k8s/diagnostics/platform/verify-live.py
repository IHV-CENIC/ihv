import json
import subprocess
from pathlib import Path
import yaml

p = Path("tmp/platform-20260910")
rows = []
for file, name in [
    ("k8s/monitoring/chirpstack-archive-deadman.yaml", "ihv-chirpstack-archive-deadman"),
    ("k8s/monitoring/prometheus-email-bridge.yaml", "ihv-prometheus-alert-email"),
    ("ingestion/dagster/k8s/dagster.yaml", "map-dagster-run-pod-health"),
    ("yolo/k8s/cvat-import-worker-autoscaler.yaml", "cvat-import-worker-autoscaler"),
    (
        "sensors/thingsboard/k8s/weather-gov-observation-sync.yaml",
        "ihv-weather-gov-observation-sync",
    ),
]:
    d = next(
        x
        for x in yaml.safe_load_all(Path(file).read_text())
        if x and x["kind"] == "CronJob" and x["metadata"]["name"] == name
    )
    ns = d["metadata"]["namespace"]
    x = json.loads(
        subprocess.check_output(["kubectl", "get", "cronjob", name, "-n", ns, "-o", "json"])
    )
    assert (
        x["spec"]["jobTemplate"]["spec"]["template"]["spec"]["affinity"]
        == d["spec"]["jobTemplate"]["spec"]["template"]["spec"]["affinity"]
    )
    rows.append(
        {
            "namespace": ns,
            "name": name,
            "lastScheduleTime": x["status"].get("lastScheduleTime"),
            "lastSuccessfulTime": x["status"].get("lastSuccessfulTime"),
        }
    )
x = json.loads(
    subprocess.check_output(
        [
            "kubectl",
            "get",
            "pods",
            "-n",
            "nrp-thingsboard",
            "-l",
            "ihv-diagnostic=platform-20260910",
            "-o",
            "json",
        ]
    )
)
print(
    "Remaining diagnostic Pods",
    [
        (x["metadata"]["name"], x["status"]["phase"], x["metadata"].get("deletionTimestamp"))
        for x in x["items"]
    ],
)
(p / "live-verification.json").write_text(json.dumps(rows, indent=2))
print(json.dumps(rows, indent=2))
