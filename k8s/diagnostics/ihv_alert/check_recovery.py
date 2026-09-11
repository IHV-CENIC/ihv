import json
import subprocess
from urllib.parse import urlencode
from urllib.request import urlopen


def kube(kind, name):
    return json.loads(
        subprocess.check_output(
            ["kubectl", "-n", "nrp-thingsboard", "get", kind, name, "-o", "json"]
        )
    )


cron = kube("cronjob", "ihv-chirpstack-archive-deadman")
print("deadman_status", json.dumps(cron["status"]))
bridge = kube("cronjob", "ihv-prometheus-alert-email")
for key, value in bridge["metadata"].get("annotations", {}).items():
    if key.endswith("last-applied-configuration"):
        continue
    try:
        state = json.loads(value)
    except ValueError:
        continue

    def walk(obj):
        if not isinstance(obj, dict):
            return
        for k, v in obj.items():
            if any(
                n in k
                for n in ("IHVWorkloadMemoryWarning", "IHVChirpStackArchiveDeadmanStale")
            ):
                print("bridge", k, json.dumps(v))
            else:
                walk(v)

    walk(state)
url = "https://prometheus.nrp-nautilus.io/api/v1/rules?" + urlencode(
    {"match[]": '{team="ihv"}'}
)
with urlopen(url, timeout=20) as r:
    data = json.load(r)
for g in data["data"]["groups"]:
    for r in g["rules"]:
        if r["name"] in ("IHVWorkloadMemoryWarning", "IHVChirpStackArchiveDeadmanStale"):
            print(
                "rule",
                json.dumps(
                    {
                        k: r.get(k)
                        for k in (
                            "name",
                            "state",
                            "health",
                            "lastError",
                            "lastEvaluation",
                            "query",
                        )
                    }
                ),
            )
