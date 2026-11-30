"""Render an isolated CASPAR image qualification Job for server admission."""

import hashlib
import json
from pathlib import Path
import re
import sys


directory = Path(__file__).resolve().parent
image, name = sys.argv[1:]
assert re.fullmatch(
    r"gitlab-registry\.nrp-nautilus\.io/ihv-cenic1/ihv/colmap-runner(?:-caspar)?@sha256:[a-f0-9]{64}",
    image,
)
fixture = (directory / "native-caspar-fixture.py").read_text()
resources = {"cpu": "1", "memory": "2Gi", "ephemeral-storage": "1Gi", "nvidia.com/gpu": "1"}
labels = {"app.kubernetes.io/name": "splat-caspar-native-qualification"}
job = {
    "apiVersion": "batch/v1",
    "kind": "Job",
    "metadata": {
        "name": name,
        "namespace": "ihv-cenic",
        "labels": labels,
        "annotations": {
            "ihv-cenic.org/fixture-sha256": hashlib.sha256(fixture.encode()).hexdigest(),
        },
    },
    "spec": {
        "activeDeadlineSeconds": 900,
        "backoffLimit": 0,
        "ttlSecondsAfterFinished": 14400,
        "template": {
            "metadata": {"labels": labels},
            "spec": {
                "restartPolicy": "Never",
                "automountServiceAccountToken": False,
                "nodeSelector": {
                    "kubernetes.io/arch": "amd64",
                    "kubernetes.io/os": "linux",
                    "topology.kubernetes.io/region": "us-west",
                },
                "imagePullSecrets": [{"name": "gitlab-registry-push"}],
                "volumes": [{"name": "scratch", "emptyDir": {"sizeLimit": "512Mi"}}],
                "containers": [
                    {
                        "name": "qualify",
                        "image": image,
                        "imagePullPolicy": "IfNotPresent",
                        "command": ["python3", "-B", "-u", "-c", fixture],
                        "env": [
                            {"name": "OMP_NUM_THREADS", "value": "1"},
                            {"name": "OPENBLAS_NUM_THREADS", "value": "1"},
                        ],
                        "resources": {"requests": resources, "limits": resources},
                        "volumeMounts": [{"name": "scratch", "mountPath": "/scratch"}],
                    }
                ],
            },
        },
    },
}
print(json.dumps(job, indent=2))
