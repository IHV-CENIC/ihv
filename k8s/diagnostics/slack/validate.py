"""Run a Slack-only delivery pair with isolated state inside Kubernetes."""

import json
from pathlib import Path
import re
import subprocess

image_match = re.search(
    r"^export FAILURE_RUNTIME_IMAGE=(\S+)$",
    Path("tmp/task-slack/build-v2.log").read_text(),
    re.M,
)
if image_match is None:
    raise ValueError("Required pattern was not found in retained input")
image = image_match.group(1)
program = (
    "import json\nfrom pathlib import Path\nfrom k8s.failure_logging.send_k8s_failure_al"
    "ert import AlertTransition, send_transition\nfrom k8s.failure_logging.k8s_failure_a"
    "lert_state import previous_status\nfrom scripts import k8s_failure_alert_webhook as"
    " webhook\noriginal = webhook.urllib.request.build_opener\ncalls = []\nclass Receive"
    "r:\n    def __init__(self, opener): self.opener = opener\n    def open(self, reques"
    "t, **kwargs):\n        response = self.opener.open(request, **kwargs)\n        call"
    "s.append(response.status)\n        return response\nwebhook.urllib.request.build_op"
    'ener = lambda *args: Receiver(original(*args))\nidentity = dict(resource_type="job"'
    ', resource_name="slack-delivery-validation", namespace="ihv-cenic")\nfor status in '
    '("failing", "failing", "ok", "ok"):\n    send_transition(AlertTransition(**identity'
    ', status=status, reason="TEST: Slack integration verification; no production outage'
    '"))\n    state = json.loads(Path("/tmp/slack-validation.json").read_text())\n    as'
    'sert previous_status(state.get("slack", {}), **identity) == status, "Slack did not '
    'accept transition"\nassert calls == [200, 200], calls\nprint(json.dumps({"slack_htt'
    'p_statuses": calls, "failure_and_recovery_accepted": True, "duplicates_suppressed":'
    " True}))\n"
)
base = json.loads(Path("/tmp/ihv-slack-workloads.json").read_text())["items"]
source = next(
    o for o in base if o["kind"] == "CronJob" and o["metadata"]["name"] == "jhub-proxy-restart"
)
affinity = source["spec"]["jobTemplate"]["spec"]["template"]["spec"].get("affinity", {})
job = {
    "apiVersion": "batch/v1",
    "kind": "Job",
    "metadata": {"name": "ihv-slack-delivery-validation-20260908", "namespace": "ihv-cenic"},
    "spec": {
        "backoffLimit": 0,
        "activeDeadlineSeconds": 180,
        "ttlSecondsAfterFinished": 86400,
        "template": {
            "spec": {
                "restartPolicy": "Never",
                "automountServiceAccountToken": False,
                "affinity": affinity,
                "containers": [
                    {
                        "name": "validate",
                        "image": image,
                        "command": ["python", "-c", program],
                        "envFrom": [{"secretRef": {"name": "ihv-failure-slack"}}],
                        "env": [
                            {"name": k, "value": v}
                            for k, v in {
                                "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "0",
                                "SEND_RECOVERY_ALERTS": "1",
                                "FAILURE_ALERT_STATE_BACKEND": "file",
                                "FAILURE_ALERT_STATE_FILE": "/tmp/slack-validation.json",
                            }.items()
                        ],
                        "resources": {
                            "requests": {"cpu": "100m", "memory": "64Mi"},
                            "limits": {"cpu": "100m", "memory": "64Mi"},
                        },
                    }
                ],
            }
        },
    },
}
result = subprocess.run(
    ["kubectl", "create", "-f", "-"], input=json.dumps(job), text=True, capture_output=True
)
print(result.stdout or result.stderr)
raise SystemExit(result.returncode)
