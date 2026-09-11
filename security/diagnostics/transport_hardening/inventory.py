import subprocess
import json

r = json.loads(
    subprocess.check_output(
        [
            "kubectl",
            "get",
            "deployments,statefulsets,cronjobs,configmaps",
            "-n",
            "nrp-thingsboard",
            "-o",
            "json",
        ]
    )
)
for o in r["items"]:

    def walk(v, path=""):
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, path + "/" + k)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, path + "/" + str(i))
        elif isinstance(v, str) and any(
            x in v for x in ["http://67.58.49.53", "http://thingsboard.nrp-nautilus.io"]
        ):
            print(
                o["kind"],
                o["metadata"]["name"],
                path,
                "contains legacy ThingsBoard HTTP origin",
            )

    walk(o.get("spec", o.get("data", {})))
