import json
import subprocess
from pathlib import Path

out = []
for ns in ["ihv-cenic", "nrp-thingsboard"]:
    data = json.loads(
        subprocess.check_output(
            [
                "kubectl",
                "-n",
                ns,
                "get",
                "deployment,statefulset,cronjob",
                "-o",
                "json",
                "--request-timeout=25s",
            ]
        )
    )
    for obj in data["items"]:
        spec = obj["spec"]
        tmpl = (
            spec["jobTemplate"]["spec"]["template"]
            if obj["kind"] == "CronJob"
            else spec["template"]
        )
        out.append(
            {
                "namespace": ns,
                "kind": obj["kind"],
                "name": obj["metadata"]["name"],
                "replicas": spec.get("replicas"),
                "schedule": spec.get("schedule"),
                "selector": spec.get("selector"),
                "containers": [
                    {"name": c["name"], "resources": c.get("resources", {})}
                    for c in tmpl["spec"]["containers"]
                ],
            }
        )
Path("tmp/ihv-rightsize-20260909/controllers.json").write_text(json.dumps(out, indent=2))
print(len(out), "controllers")
for obj in out:
    if obj.get("replicas") == 0:
        continue
    for c in obj["containers"]:
        r = c["resources"]
        print(obj["namespace"], obj["kind"], obj["name"], c["name"], json.dumps(r))
