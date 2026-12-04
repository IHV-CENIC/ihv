import json
import subprocess
from pathlib import Path

out = {}


def get(ns, kind):
    return json.loads(
        subprocess.check_output(["kubectl", "-n", ns, "get", kind, "-o", "json"], text=True)
    )["items"]


out["thingsboard_deployments"] = [
    {
        "name": d["metadata"]["name"],
        "desired": d["spec"]["replicas"],
        "ready": d.get("status", {}).get("readyReplicas", 0),
        "available": d.get("status", {}).get("availableReplicas", 0),
    }
    for d in get("nrp-thingsboard", "deployments")
    if d["metadata"]["name"].startswith("thingsboard-native-")
]
out["collectors"] = [
    {
        "name": d["metadata"]["name"],
        "schedule": d["spec"]["schedule"],
        "suspended": d["spec"].get("suspend", False),
        "status": d.get("status", {}),
    }
    for d in get("ihv-cenic", "cronjobs")
    if d["metadata"]["name"] == "ihv-weather-gov-observation-sync"
]
# PurpleAir is a Deployment, not a CronJob.
out["collector_deployments"] = [
    {
        "name": d["metadata"]["name"],
        "desired": d["spec"]["replicas"],
        "ready": d.get("status", {}).get("readyReplicas", 0),
    }
    for d in get("ihv-cenic", "deployments")
    if d["metadata"]["name"] == "ihv-purpleair-sync"
]
Path("tmp/task-credential-containment/assurance/kubernetes.json").write_text(
    json.dumps(out, indent=2) + "\n"
)
print(json.dumps(out, indent=2))
assert all(
    x["ready"] == x["desired"] == x["available"] for x in out["thingsboard_deployments"]
)
assert all(not x["suspended"] for x in out["collectors"])
assert [x["ready"] == x["desired"] == 1 for x in out["collector_deployments"]] == [True]
