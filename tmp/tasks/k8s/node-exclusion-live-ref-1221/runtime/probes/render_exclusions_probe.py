"""Render a read-only probe Job from the proxy restart CronJob of the repository.

Usage: render_exclusions_probe.py NAME RUNTIME_IMAGE > job.json

The Job keeps the CronJob's service account, runtime init container, and /registry mount,
runs the new runtime image, and replaces the restart with a read of the Deployment piped to
k8s.nodes.current_exclusions. It patches nothing and has no secrets, so it sends no message.
"""

import json
from pathlib import Path
import sys

import yaml

name, image = sys.argv[1], sys.argv[2]
manifest = Path(__file__).resolve().parents[6] / "notebooks/k8s/jhub-proxy-restart.yaml"
cronjob = next(
    doc for doc in yaml.safe_load_all(manifest.read_text()) if doc and doc["kind"] == "CronJob"
)
template = cronjob["spec"]["jobTemplate"]["spec"]["template"]
template.setdefault("metadata", {}).setdefault("labels", {})["app.kubernetes.io/component"] = (
    "probe"
)
pod = template["spec"]
pod["initContainers"][0]["image"] = image
container = pod["containers"][0]
container["command"] = [
    "/bin/sh",
    "-c",
    "kubectl -n ihv-cenic get deployment proxy -o json"
    " | python3 -m k8s.nodes.current_exclusions",
]
container["env"] = [{"name": "PYTHONPATH", "value": "/scripts"}]
container.pop("envFrom", None)
job = {
    "apiVersion": "batch/v1",
    "kind": "Job",
    "metadata": {
        "name": name,
        "namespace": "ihv-cenic",
        "labels": {"app.kubernetes.io/component": "probe"},
    },
    "spec": {
        "backoffLimit": 0,
        "activeDeadlineSeconds": 300,
        "ttlSecondsAfterFinished": 3600,
        "template": template,
    },
}
json.dump(job, sys.stdout, indent=2)
