"""Write a one-off delivery-validation Job from the Prometheus bridge CronJob.

Usage: kubectl get cronjob ihv-prometheus-alert-email -o json \
         | python3 validation.py RUNTIME_IMAGE JOB_NAME > validation.json

The Job runs the bridge with ``--validate-delivery``. That mode sends one labeled failure and
one labeled recovery with a temporary file state. It never reads or changes the bridge state.
"""

import json
import sys

image, name = sys.argv[1:3]
cronjob = json.load(sys.stdin)
template = cronjob["spec"]["jobTemplate"]
spec = template["spec"]
pod = spec["template"]["spec"]
for container in pod.get("initContainers", []):
    if "ihv-failure-runtime@" in container["image"]:
        container["image"] = image
bridge = pod["containers"][0]
assert bridge["command"][-1] == "k8s.monitoring.prometheus_alert_email_bridge", bridge[
    "command"
]
bridge["command"] = [*bridge["command"], "--validate-delivery"]
spec["backoffLimit"] = 0
spec["activeDeadlineSeconds"] = 300
labels = {
    **template.get("metadata", {}).get("labels", {}),
    "app.kubernetes.io/component": "probe",
}
job = {
    "apiVersion": "batch/v1",
    "kind": "Job",
    "metadata": {
        "name": name,
        "namespace": cronjob["metadata"]["namespace"],
        "labels": labels,
    },
    "spec": spec,
}
json.dump(job, sys.stdout, indent=2)
