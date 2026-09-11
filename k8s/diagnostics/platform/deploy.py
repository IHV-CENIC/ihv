import json
import subprocess
from pathlib import Path
import yaml

out = Path("tmp/platform-20260910")
targets = [
    ("k8s/monitoring/chirpstack-archive-deadman.yaml", "ihv-chirpstack-archive-deadman"),
    ("k8s/monitoring/prometheus-email-bridge.yaml", "ihv-prometheus-alert-email"),
    ("ingestion/dagster/k8s/dagster.yaml", "map-dagster-run-pod-health"),
    ("yolo/k8s/cvat-import-worker-autoscaler.yaml", "cvat-import-worker-autoscaler"),
    (
        "sensors/thingsboard/k8s/weather-gov-observation-sync.yaml",
        "ihv-weather-gov-observation-sync",
    ),
]
patches = []
for path, name in targets:
    d = next(
        x
        for x in yaml.safe_load_all(Path(path).read_text())
        if x and x["kind"] == "CronJob" and x["metadata"]["name"] == name
    )
    ns = d["metadata"]["namespace"]
    live = json.loads(
        subprocess.check_output(["kubectl", "get", "cronjob", name, "-n", ns, "-o", "json"])
    )
    snapshot = out / (name + "-before.json")
    snapshot.write_text(json.dumps(live))
    snapshot.chmod(0o600)
    affinity = d["spec"]["jobTemplate"]["spec"]["template"]["spec"]["affinity"]
    patch = [
        {"op": "test", "path": "/metadata/uid", "value": live["metadata"]["uid"]},
        {
            "op": "add",
            "path": "/spec/jobTemplate/spec/template/spec/affinity",
            "value": affinity,
        },
    ]
    p = out / (name + "-patch.json")
    p.write_text(json.dumps(patch))
    args = [
        "kubectl",
        "patch",
        "cronjob",
        name,
        "-n",
        ns,
        "--type=json",
        "--patch-file",
        str(p),
    ]
    subprocess.run(args + ["--dry-run=server"], check=True)
    patches.append((args, ns, name, affinity))
for args, ns, name, affinity in patches:
    # State annotations change every minute.
    # Refresh the version test immediately before patching.
    live = json.loads(
        subprocess.check_output(["kubectl", "get", "cronjob", name, "-n", ns, "-o", "json"])
    )
    p = Path(args[-1])
    patch = json.loads(p.read_text())
    patch[0]["value"] = live["metadata"]["uid"]
    p.write_text(json.dumps(patch))
    subprocess.run(args, check=True)
    live = json.loads(
        subprocess.check_output(["kubectl", "get", "cronjob", name, "-n", ns, "-o", "json"])
    )
    assert live["spec"]["jobTemplate"]["spec"]["template"]["spec"]["affinity"] == affinity
print("Five CronJob placement policies verified.")
