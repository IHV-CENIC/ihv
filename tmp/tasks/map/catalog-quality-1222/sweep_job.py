"""Write a read-only Job that runs sweep.py on a list of maps.

Usage: python3 sweep_job.py [NAME MAPS.jsonl [--detail]] > JOB.yaml

With no arguments it writes the r3 Job on maps-sweep.jsonl (sweep-job.yaml). --detail sets
SWEEP_DETAIL=1, so each result also lists its tiles and hole boxes.

The Job carries sweep.py and its two inputs gzip-compressed and base64-encoded in its
environment, so it needs no ConfigMap and no volume but an emptyDir. sweep.py prints each
result line to the log, and the waiter saves the log, so a lost Pod loses no finished map.
"""

import base64
import gzip
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:"
    "8e37ce9dfc017efbb23f6e90b4d8ca477bb3f93b1671b2f5b9de2bdd041ded83"
)
NAME = sys.argv[1] if len(sys.argv) > 1 else "catalog-quality-sweep-1222-r3"
MAPS = sys.argv[2] if len(sys.argv) > 2 else "maps-sweep.jsonl"
DETAIL = "--detail" in sys.argv[3:]


def core_services_exclusions():
    """Return the core-services node exclusions from a tracked manifest that carries them."""
    text = (HERE.parents[3] / "storage/k8s/regional-s3-artifacts.yaml").read_text()
    block = text.split("# node-exclusions: core-services", 1)[1].splitlines()[1:]
    names = []
    for line in block:
        match = re.match(r"\s*- (\S+)$", line)
        if not match:
            break
        names.append(match.group(1))
    if len(names) < 10:
        raise SystemExit(f"only {len(names)} excluded nodes found")
    return names


def packed(name):
    """Return one input file gzip-compressed and base64-encoded."""
    return base64.b64encode(gzip.compress((HERE / name).read_bytes(), mtime=0)).decode()


SCRIPT = """set -eu
cd /work
python3 -c 'import base64, gzip, os
names = [("SWEEP_PY", "sweep.py"), ("SWEEP_MAPS", "maps.jsonl"),
         ("SWEEP_BLOCKS", "blocks.geojson")]
for env, name in names:
    open(name, "wb").write(gzip.decompress(base64.b64decode(os.environ[env])))'
# A node that cannot reach the public S3 endpoint fails here at once instead of hanging.
python3 -c 'import json, urllib.request
url = json.loads(open("maps.jsonl").readline())["href"]
request = urllib.request.Request(url, headers={"Range": "bytes=0-1023"})
reply = urllib.request.urlopen(request, timeout=20)
print("network check", reply.status, len(reply.read()), "bytes", flush=True)'
case "$S3_ENDPOINT_URL" in https://*) https=YES ;; *) https=NO ;; esac
export AWS_S3_ENDPOINT="${S3_ENDPOINT_URL#*://}" AWS_HTTPS="$https" AWS_VIRTUAL_HOSTING=FALSE
exec python3 sweep.py maps.jsonl blocks.geojson sweep.jsonl 8
"""

job = {
    "apiVersion": "batch/v1",
    "kind": "Job",
    "metadata": {
        "name": NAME,
        "namespace": "ihv-cenic",
        "labels": {
            "app.kubernetes.io/name": "catalog-quality-sweep",
            "app.kubernetes.io/component": "map-trial",
        },
    },
    "spec": {
        "backoffLimit": 2,
        "activeDeadlineSeconds": 43200,
        "ttlSecondsAfterFinished": 86400,
        "template": {
            "metadata": {"labels": {"app.kubernetes.io/name": "catalog-quality-sweep"}},
            "spec": {
                "restartPolicy": "Never",
                "automountServiceAccountToken": False,
                "securityContext": {"seccompProfile": {"type": "RuntimeDefault"}},
                "imagePullSecrets": [{"name": "gitlab-registry-push"}],
                # The core-services exclusions keep it off nodes with known faults. The first
                # r2 Pod sat on nautilus-it-gpu06, which could not finish a TLS handshake.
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
                        ],
                        "requiredDuringSchedulingIgnoredDuringExecution": {
                            "nodeSelectorTerms": [
                                {
                                    "matchExpressions": [
                                        {
                                            "key": "kubernetes.io/hostname",
                                            "operator": "NotIn",
                                            "values": core_services_exclusions(),
                                        }
                                    ]
                                }
                            ]
                        },
                    }
                },
                "containers": [
                    {
                        "name": "sweep",
                        "image": IMAGE,
                        "command": ["sh", "-c", SCRIPT],
                        "env": [
                            {"name": "AWS_EC2_METADATA_DISABLED", "value": "true"},
                            {"name": "SWEEP_PY", "value": packed("sweep.py")},
                            {"name": "SWEEP_MAPS", "value": packed(MAPS)},
                            {"name": "SWEEP_BLOCKS", "value": packed("blocks.geojson")},
                        ]
                        + ([{"name": "SWEEP_DETAIL", "value": "1"}] if DETAIL else []),
                        "envFrom": [{"secretRef": {"name": "s3-credentials"}}],
                        "resources": {
                            "requests": {
                                "cpu": "8",
                                "memory": "64Gi",
                                "ephemeral-storage": "4Gi",
                            },
                            "limits": {
                                "cpu": "8",
                                "memory": "64Gi",
                                "ephemeral-storage": "8Gi",
                            },
                        },
                        "securityContext": {"allowPrivilegeEscalation": False},
                        "volumeMounts": [{"name": "work", "mountPath": "/work"}],
                    }
                ],
                "volumes": [{"name": "work", "emptyDir": {"sizeLimit": "4Gi"}}],
            },
        },
    },
}
print(json.dumps(job, indent=1))
