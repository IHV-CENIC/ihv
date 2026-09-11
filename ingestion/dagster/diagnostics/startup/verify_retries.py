"""Exercise real Job retries using isolated missing-ConfigMap mount fixtures."""

import json
from pathlib import Path
import time
from kubernetes import client
from dagster_k8s.client import DagsterKubernetesClient
from ingestion.dagster.dagster_k8s_executor import retry_stalled_mount_pods

configuration = client.Configuration()
configuration.host = "http://127.0.0.1:18081"
transport = client.ApiClient(configuration)
api = DagsterKubernetesClient.production_client(
    core_api_override=client.CoreV1Api(transport),
    batch_api_override=client.BatchV1Api(transport),
)
namespace = "ihv-cenic"
image = json.loads(Path("tmp/task-slack/deployment.json").read_text())[0]["image"]
records = []
for case in ("recover", "exhaust"):
    name = f"dagster-mount-retry-{case}-0908"
    cm_name = name + "-volume"
    body = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {"name": name, "labels": {"ihv-task": "mount-retry-test"}},
        "spec": {
            "backoffLimit": 2,
            "activeDeadlineSeconds": 240,
            "ttlSecondsAfterFinished": 3600,
            "template": {
                "spec": {
                    "restartPolicy": "Never",
                    "automountServiceAccountToken": False,
                    "nodeSelector": {
                        "kubernetes.io/hostname": "nautilus-it-cpu11.fullerton.edu"
                    },
                    "volumes": [{"name": "mount", "configMap": {"name": cm_name}}],
                    "containers": [
                        {
                            "name": "probe",
                            "image": image,
                            "command": [
                                "python",
                                "-c",
                                (
                                    'from pathlib import Path; assert Path("/probe/value")'
                                    '.read_text()=="ready"; print("mount recovered")'
                                ),
                            ],
                            "volumeMounts": [
                                {"name": "mount", "mountPath": "/probe", "readOnly": True}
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
    api.batch_api.create_namespaced_job(namespace, body)
    started = time.monotonic()
    deleted = []
    created_cm = False
    while time.monotonic() - started < 220:
        deleted_now = retry_stalled_mount_pods(
            api, job_name=name, namespace=namespace, startup_timeout_seconds=5
        )
        if deleted_now:
            deleted.extend(deleted_now)
            print(
                json.dumps(
                    {
                        "case": case,
                        "retry_pods": deleted_now,
                        "seconds": round(time.monotonic() - started, 1),
                    }
                ),
                flush=True,
            )
        if case == "recover" and deleted and not created_cm:
            api.core_api.create_namespaced_config_map(
                namespace, {"metadata": {"name": cm_name}, "data": {"value": "ready"}}
            )
            created_cm = True
        status = api.batch_api.read_namespaced_job_status(name, namespace).status
        if status.succeeded:
            assert case == "recover" and len(deleted) == 1
            break
        if any(c.type == "Failed" and c.status == "True" for c in status.conditions or []):
            assert case == "exhaust" and len(deleted) == 3
            assert any(c.reason == "BackoffLimitExceeded" for c in status.conditions or [])
            break
        time.sleep(2)
    else:
        raise AssertionError("Fixture did not reach its expected terminal result")
    record = {
        "case": case,
        "replaced_pods": deleted,
        "failed_count": status.failed,
        "succeeded": status.succeeded,
        "conditions": [(c.type, c.reason) for c in status.conditions or []],
        "seconds": round(time.monotonic() - started, 1),
    }
    records.append(record)
    print(json.dumps(record), flush=True)
Path("tmp/task-dagster-startup/live-retry-results.json").write_text(
    json.dumps(records, indent=2) + "\n"
)
