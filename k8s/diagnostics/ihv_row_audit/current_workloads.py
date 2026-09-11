import json
import subprocess

pods = {}
for ns in ["ihv-cenic", "nrp-thingsboard"]:
    d = json.loads(
        subprocess.check_output(
            ["kubectl", "-n", ns, "get", "pods", "-o", "json", "--request-timeout=15s"]
        )
    )
    for p in d["items"]:
        pods[ns + "/" + p["metadata"]["name"]] = {
            "phase": p["status"]["phase"],
            "deleting": p["metadata"].get("deletionTimestamp"),
            "owner": p["metadata"].get("ownerReferences", []),
            "ready": all(
                c.get("ready", False) for c in p["status"].get("containerStatuses", [])
            ),
        }
with open("tmp/ihv-row-audit-20260909/current-workloads.json", "w") as f:
    json.dump(pods, f)
print(len(pods), "current pod objects")
