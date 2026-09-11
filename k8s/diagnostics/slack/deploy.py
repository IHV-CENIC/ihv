"""Patch only failure-runtime images and Slack references on existing CronJobs."""

import json
from pathlib import Path
import re
import subprocess

log = Path("tmp/task-slack/build-v2.log").read_text()
image_match = re.search(r"^export FAILURE_RUNTIME_IMAGE=(\S+)$", log, re.M)
if image_match is None:
    raise ValueError("Required pattern was not found in retained input")
image = image_match.group(1)
records = []
for namespace in ("ihv-cenic", "nrp-thingsboard"):
    objects = json.loads(
        subprocess.check_output(["kubectl", "-n", namespace, "get", "cronjobs", "-o", "json"])
    )
    for obj in objects["items"]:
        spec = obj["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        initializers = [
            c
            for c in spec.get("initContainers", [])
            if "/ihv-failure-runtime@" in c.get("image", "")
        ]
        if not initializers:
            continue
        containers = []
        for c in spec["containers"]:
            refs = c.get("envFrom", [])
            if not any(
                r.get("secretRef", {}).get("name")
                in ("jhub-hub-restart-email", "ihv-prometheus-email-smtp")
                for r in refs
            ):
                continue
            refs = [
                r for r in refs if r.get("secretRef", {}).get("name") != "ihv-failure-slack"
            ]
            refs.append({"secretRef": {"name": "ihv-failure-slack", "optional": True}})
            containers.append({"name": c["name"], "envFrom": refs})
        assert containers, obj["metadata"]["name"]
        patch = {
            "spec": {
                "jobTemplate": {
                    "spec": {
                        "template": {
                            "spec": {
                                "initContainers": [
                                    {"name": c["name"], "image": image} for c in initializers
                                ],
                                "containers": containers,
                            }
                        }
                    }
                }
            }
        }
        name = obj["metadata"]["name"]
        result = subprocess.run(
            [
                "kubectl",
                "-n",
                namespace,
                "patch",
                "cronjob",
                name,
                "--type=strategic",
                "--patch-file=/dev/stdin",
            ],
            input=json.dumps(patch),
            text=True,
            capture_output=True,
        )
        if result.returncode:
            raise SystemExit(result.stderr)
        actual = json.loads(
            subprocess.check_output(
                ["kubectl", "-n", namespace, "get", "cronjob", name, "-o", "json"]
            )
        )["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        assert all(
            next(c for c in actual["initContainers"] if c["name"] == init["name"])["image"]
            == image
            for init in initializers
        )
        assert all(
            next(c for c in actual["containers"] if c["name"] == wanted["name"])["envFrom"]
            == wanted["envFrom"]
            for wanted in containers
        )
        records.append(
            {
                "namespace": namespace,
                "cronjob": name,
                "image": image,
                "slack_containers": [c["name"] for c in containers],
            }
        )
        print(namespace, name, "verified", flush=True)
Path("tmp/task-slack/deployment.json").write_text(json.dumps(records, indent=2) + "\n")
