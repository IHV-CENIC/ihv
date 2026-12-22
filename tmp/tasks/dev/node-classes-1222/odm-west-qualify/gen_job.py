"""Write the probe Job that runs probe.py in one Dagster image.

Usage: python gen_job.py IMAGE OUT_YAML
"""

import sys
from pathlib import Path

import yaml

image, out = sys.argv[1:3]
script = (Path(__file__).parent / "probe.py").read_text()
job = {
    "apiVersion": "batch/v1",
    "kind": "Job",
    "metadata": {"name": "odm-west-probe-1222", "namespace": "ihv-cenic"},
    "spec": {
        "backoffLimit": 0,
        "activeDeadlineSeconds": 600,
        "template": {
            "spec": {
                "restartPolicy": "Never",
                "affinity": {
                    "nodeAffinity": {
                        "preferredDuringSchedulingIgnoredDuringExecution": [
                            {
                                "weight": 100,
                                "preference": {
                                    "matchExpressions": [
                                        {
                                            "key": "topology.kubernetes.io/region",
                                            "operator": "In",
                                            "values": ["us-west"],
                                        }
                                    ]
                                },
                            }
                        ]
                    }
                },
                "containers": [
                    {
                        "name": "probe",
                        "image": image,
                        "imagePullPolicy": "IfNotPresent",
                        "command": ["python", "-c", script],
                        "env": [
                            {
                                "name": "IHV_NODE_EXCLUSIONS_PATH",
                                "value": "/etc/ihv/node-exclusions/"
                                "cluster-node-exclusions.json.gz",
                            }
                        ],
                        "resources": {
                            "requests": {"cpu": "200m", "memory": "512Mi"},
                            "limits": {"cpu": "1", "memory": "1Gi"},
                        },
                        "volumeMounts": [
                            {
                                "name": "node-exclusions",
                                "mountPath": "/etc/ihv/node-exclusions",
                                "readOnly": True,
                            }
                        ],
                    }
                ],
                "volumes": [
                    {"name": "node-exclusions", "configMap": {"name": "ihv-node-exclusions"}}
                ],
            }
        },
    },
}
Path(out).write_text(yaml.safe_dump(job, sort_keys=False))
