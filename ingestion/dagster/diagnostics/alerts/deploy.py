import json
import re
import subprocess
from pathlib import Path

prefix = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:"
log = Path("tmp/alerts-20260910/dagster-build.log").read_text()
match = re.search(
    r"^export MAP_DAGSTER_IMAGE=(" + re.escape(prefix) + r"[a-f0-9]{64})$", log, re.M
)
if not match:
    raise SystemExit("Build has not reported a verified immutable image")
image = match[1]


def get(kind, name):
    return json.loads(
        subprocess.check_output(
            ["kubectl", "get", kind, name, "-n", "ihv-cenic", "-o", "json"], text=True
        )
    )


def patch(kind, name, operations):
    subprocess.run(
        [
            "kubectl",
            "patch",
            kind,
            name,
            "-n",
            "ihv-cenic",
            "--type=json",
            "-p",
            json.dumps(operations),
        ],
        check=True,
    )


cm = get("configmap", "map-dagster-instance-object-v1")
old = cm["data"]["dagster.yaml"]
new = re.sub(re.escape(prefix) + r"[a-f0-9]{64}", image, old)
assert new != old
patch(
    "configmap",
    "map-dagster-instance-object-v1",
    [
        {"op": "test", "path": "/data/dagster.yaml", "value": old},
        {"op": "replace", "path": "/data/dagster.yaml", "value": new},
    ],
)
for name in ["map-dagster-webserver", "map-dagster-daemon"]:
    d = get("deployment", name)
    containers = d["spec"]["template"]["spec"]["containers"]
    assert len(containers) == 1 and containers[0]["image"].startswith(prefix)
    p = "/spec/template/spec/containers/0/image"
    patch(
        "deployment",
        name,
        [
            {"op": "test", "path": p, "value": containers[0]["image"]},
            {"op": "replace", "path": p, "value": image},
        ],
    )
manifest_path = Path("ingestion/dagster/k8s/dagster.yaml")
s = manifest_path.read_text()
s, n = re.subn(re.escape(prefix) + r"[a-f0-9]{64}", image, s)
assert n == 3
manifest_path.write_text(s)
Path("tmp/alerts-20260910/deployed-image.txt").write_text(image + "\n")
print(image)
