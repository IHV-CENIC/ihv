"""Write the probe Pod for a failure-runtime build of the alert-thread change.

Usage: python3 probe.py RUNTIME_IMAGE POD_NAME AFFINITY_JSON > probe.json

Four containers use the runtime package that the init container copies to /scripts:

- bash, python, rclone: each wrapper runs a failing and then a passing command with the
  sender on and every channel off. Nothing goes to S3, SMTP, Slack, or a webhook.
- thread: send_transition runs failing, failing, ok, failing with a fake SMTP send, and
  prints the subject and the reply headers of each message.
"""

import json
import sys

image, name, affinity_path = sys.argv[1:4]
affinity = json.load(open(affinity_path))

QUIET = {
    "PERSIST_FAILURE_LOGS": "0",
    "SEND_FAILURE_ALERTS": "1",
    "SEND_RECOVERY_ALERTS": "1",
    "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "0",
    "SLACK_WEBHOOK_URL": "",
    "FAILURE_ALERT_WEBHOOK_URL": "",
    "FAILURE_ALERT_STATE_BACKEND": "file",
    "PYTHONPATH": "/scripts",
    "PYTHONDONTWRITEBYTECODE": "1",
    "HOME": "/tmp",
    "RESOURCE_TYPE": "job",
    "RESOURCE_NAME": name,
}
STATE = (
    "python3 -c 'import json,sys; "
    'r=list(json.load(open(sys.argv[1]))["resources"].values()); '
    'print("state records", len(r), [(x["status"], "thread" in x) for x in r])\' '
)


def env(extra: dict[str, str]) -> list[dict[str, object]]:
    values = [{"name": k, "value": v} for k, v in {**QUIET, **extra}.items()]
    return values + [
        {
            "name": "POD_NAMESPACE",
            "valueFrom": {"fieldRef": {"fieldPath": "metadata.namespace"}},
        }
    ]


def container(cname: str, cimage: str, shell: str, script: str, extra: dict[str, str]):
    return {
        "name": cname,
        "image": cimage,
        "command": [shell, "-c", script],
        "env": env(extra),
        "resources": {
            "requests": {"cpu": "100m", "memory": "128Mi"},
            "limits": {"cpu": "100m", "memory": "128Mi"},
        },
        "securityContext": {
            "allowPrivilegeEscalation": False,
            "readOnlyRootFilesystem": True,
            "capabilities": {"drop": ["ALL"]},
        },
        "volumeMounts": [
            {"name": "scripts-volume", "mountPath": "/scripts", "readOnly": True},
            {"name": "temporary", "mountPath": "/tmp"},
        ],
    }


K8S = (
    "alpine/k8s:1.34.9@sha256:72c921a10c53ab749674e828ad12b776d006481c852bba7dd89e149ceed666f3"
)
PYTHON = (
    "python:3.14.7-alpine3.24@sha256:"
    "05b2b8b732ecd268fee8727a369f936f022d1321b59befd13c30ede22769dcdc"
)
RCLONE = (
    "rclone/rclone:1.75.0@sha256:"
    "b06aed988cf5967de7c25be5925240983981c757f4ed1ac9d2fa659d51d60548"
)
THREAD = r"""
import os
from k8s.alerting import audit, smtp
from k8s.alerting import send_failure_alert as sender
sent = []
smtp.send_message = lambda message, _settings: sent.append(message)
audit.record_delivery = lambda _settings, _record: None
os.environ.update(
    SMTP_HOST="smtp.invalid", SMTP_PORT="587", SMTP_SECURITY="none",
    SMTP_FROM="probe@ihv-cenic.invalid", ALERT_EMAIL_TO="probe@ihv-cenic.invalid",
    FAILURE_ALERT_AUDIT_URL="https://audit.invalid/events", FAILURE_ALERT_AUDIT_TOKEN="probe",
    FAILURE_ALERT_NOTIFICATIONS_ENABLED="1", FAILURE_ALERT_STATE_FILE="/tmp/thread.json",
    ALERT_EMAIL_SUBJECT_PREFIX="[probe]",
)
for status in ("failing", "failing", "ok", "failing"):
    sender.send_transition(
        sender.AlertTransition("job", "alert-thread-probe", "ihv-cenic", status=status)
    )
ids = [str(m["Message-ID"]) for m in sent]
for m in sent:
    links = [ids.index(v) if v in ids else v for v in (m["In-Reply-To"],)]
    refs = [ids.index(v) for v in str(m["References"] or "").split()]
    first = m.get_content().splitlines()[0]
    print(f"{m['Subject']} | first line: {first} | replies to: {links} | references: {refs}")
print("messages", len(sent), "distinct ids", len(set(ids)))
"""

pod = {
    "apiVersion": "v1",
    "kind": "Pod",
    "metadata": {
        "name": name,
        "namespace": "ihv-cenic",
        "labels": {
            "app.kubernetes.io/name": "alert-thread-probe",
            "app.kubernetes.io/component": "probe",
        },
    },
    "spec": {
        "restartPolicy": "Never",
        "automountServiceAccountToken": False,
        "affinity": affinity,
        "securityContext": {
            "runAsNonRoot": True,
            "runAsUser": 1000,
            "runAsGroup": 1000,
            "seccompProfile": {"type": "RuntimeDefault"},
        },
        "initContainers": [
            {
                "name": "install-runtime-scripts",
                "image": image,
                "command": ["/bin/sh", "-ec", "cp -R /opt/ihv-runtime/. /runtime/"],
                "resources": {
                    "requests": {"cpu": "50m", "memory": "64Mi"},
                    "limits": {"cpu": "50m", "memory": "64Mi"},
                },
                "securityContext": {
                    "allowPrivilegeEscalation": False,
                    "capabilities": {"drop": ["ALL"]},
                },
                "volumeMounts": [{"name": "scripts-volume", "mountPath": "/runtime"}],
            }
        ],
        "containers": [
            container(
                "bash",
                K8S,
                "bash",
                "w=/scripts/k8s/failure_logging/wrap_k8s_job_with_logging.sh; "
                '"$w" bash -c "echo probe failure >&2; exit 5"; echo "failure run exit $?"; '
                '"$w" bash -c true; echo "success run exit $?"; ' + STATE + "/tmp/bash.json",
                {"FAILURE_ALERT_STATE_FILE": "/tmp/bash.json", "TMPDIR": "/tmp"},
            ),
            container(
                "python",
                PYTHON,
                "/bin/sh",
                "m=k8s.failure_logging.run_with_python_failure_logging; "
                'python -u -m $m -- /bin/sh -c "exit 5"; echo "failure run exit $?"; '
                'python -u -m $m -- /bin/sh -c true; echo "success run exit $?"; '
                + STATE.replace("python3", "python")
                + "/tmp/python.json",
                {"FAILURE_ALERT_STATE_FILE": "/tmp/python.json"},
            ),
            container(
                "rclone",
                RCLONE,
                "/bin/sh",
                "w=/scripts/k8s/failure_logging/run_with_rclone_failure_logging.sh; "
                '"$w" /bin/sh -c "exit 5"; echo "failure run exit $?"; '
                '"$w" /bin/sh -c true; echo "success run exit $?"',
                {"FAILURE_ALERT_STATE_FILE": "/tmp/rclone.json"},
            ),
            container(
                "thread",
                PYTHON,
                "/bin/sh",
                "python -u -c '" + THREAD.replace("'", "'\"'\"'") + "'",
                {},
            ),
        ],
        "volumes": [
            {"name": "scripts-volume", "emptyDir": {}},
            {"name": "temporary", "emptyDir": {}},
        ],
    },
}
json.dump(pod, sys.stdout, indent=2)
