"""Write the Job that runs sender_timeout_test.sh in the ihv-wal-g receiver image.

Run from the repository root: python3 tmp/tasks/dev/walg-sender-timeout-1222/gen_job.py

The Job copies the image, user, and node rules of the alert-audit WAL-G receiver, and it adds
the nodes that cannot start containers or pull images. It mounts no secret and no claim.
"""

import copy
from pathlib import Path

import yaml

HERE = Path(__file__).parent
RECEIVER = Path("k8s/monitoring/alert-audit-postgres-walg.yaml")
EXTRA_NOT_IN = ["patternlab.calit2.optiputer.net"]

deployment = next(
    d for d in yaml.safe_load_all(RECEIVER.read_text()) if d and d.get("kind") == "Deployment"
)
pod = deployment["spec"]["template"]["spec"]
container = pod["containers"][0]
affinity = copy.deepcopy(pod["affinity"])
terms = affinity["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]
for term in terms["nodeSelectorTerms"]:
    term["matchExpressions"].append(
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": EXTRA_NOT_IN,
        }
    )

job = {
    "apiVersion": "batch/v1",
    "kind": "Job",
    "metadata": {
        "name": "walg-sender-timeout-test-1222-r2",
        "namespace": "ihv-cenic",
        "labels": {"app.kubernetes.io/name": "walg-sender-timeout-test"},
    },
    "spec": {
        "backoffLimit": 0,
        "activeDeadlineSeconds": 1200,
        "template": {
            "metadata": {"labels": {"app.kubernetes.io/name": "walg-sender-timeout-test"}},
            "spec": {
                "restartPolicy": "Never",
                "automountServiceAccountToken": False,
                "activeDeadlineSeconds": 1140,
                "imagePullSecrets": pod["imagePullSecrets"],
                "securityContext": pod["securityContext"],
                "affinity": affinity,
                "containers": [
                    {
                        "name": "test",
                        "image": container["image"],
                        "command": ["/bin/bash", "-c"],
                        "args": [(HERE / "sender_timeout_test.sh").read_text()],
                        "securityContext": container["securityContext"],
                        "resources": {
                            "requests": {
                                "cpu": "500m",
                                "memory": "1Gi",
                                "ephemeral-storage": "2Gi",
                            },
                            "limits": {
                                "cpu": "600m",
                                "memory": "1Gi",
                                "ephemeral-storage": "2Gi",
                            },
                        },
                        "volumeMounts": [
                            {"name": "work", "mountPath": "/work"},
                            {"name": "tmp", "mountPath": "/tmp"},
                        ],
                    }
                ],
                "volumes": [
                    {"name": "work", "emptyDir": {"sizeLimit": "1536Mi"}},
                    {"name": "tmp", "emptyDir": {"sizeLimit": "256Mi"}},
                ],
            },
        },
    },
}
(HERE / "job.yaml").write_text(yaml.safe_dump(job, sort_keys=False, width=1000))
print("wrote", HERE / "job.yaml")
