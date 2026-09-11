import json
import subprocess
from pathlib import Path

base = Path("tmp/task-logging-runtime")
for ns, names in {
    "ihv-cenic": ["k8s-failure-logging-scripts"],
    "nrp-thingsboard": [
        "ihv-prometheus-alert-email-scripts",
        "influx-bridge-script",
        "influx-metadata-snapshot",
        "influx-restore-drill",
        "influx-standby-reconcile",
        "influx-watchdog",
    ],
}.items():
    snapshot = subprocess.check_output(
        [
            "kubectl",
            "-n",
            ns,
            "get",
            "deployments,statefulsets,daemonsets,cronjobs,pods",
            "-o",
            "json",
        ]
    )
    (base / f"{ns}-before-removal.json").write_bytes(snapshot)
    for w in json.loads(snapshot)["items"]:
        if w["kind"] == "Pod":
            if w["status"]["phase"] in ("Succeeded", "Failed"):
                continue
            pod = w["spec"]
        elif w["kind"] == "CronJob":
            pod = w["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        else:
            pod = w["spec"]["template"]["spec"]
        assert not any(
            (v.get("configMap") or {}).get("name") in names for v in pod.get("volumes", [])
        ), w["metadata"]["name"]
    saved = subprocess.check_output(
        ["kubectl", "-n", ns, "get", "configmap", *names, "-o", "json"]
    )
    (base / f"{ns}-removed-configmaps.json").write_bytes(saved)
    subprocess.run(["kubectl", "-n", ns, "delete", "configmap", *names], check=True)
