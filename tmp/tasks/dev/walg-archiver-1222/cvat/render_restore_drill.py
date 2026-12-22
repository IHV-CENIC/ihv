"""Render a restore drill Job for the CVAT WAL-G archive from the tracked receiver spec."""

import copy
import importlib.util
import sys
from pathlib import Path
import yaml

# Load the qualification renderer without writing __pycache__ into the task record.
sys.dont_write_bytecode = True

root = Path("/Users/joeording/ihv-cenic/ihv")
spec = importlib.util.spec_from_file_location(
    "qual_render", root / "tmp/tasks/dev/walg-archiver-1222/qual/render.py"
)
qual = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qual)
query = sys.argv[1]
script = qual.RESTORE_SCRIPT.replace(
    "psql -h /tmp -U postgres -d qual -XAtc "
    """"SELECT id || ' ' || stage FROM qual_marker ORDER BY id\"""",
    f'psql -h /tmp -U postgres -d cvat -XAtc "{query}"',
)
assert script != qual.RESTORE_SCRIPT
deployment = next(
    d
    for d in yaml.safe_load_all((root / "vision/cvat/k8s/cvat-postgres-walg.yaml").read_text())
    if d["kind"] == "Deployment"
)
pod = copy.deepcopy(deployment["spec"]["template"]["spec"])
c = pod["containers"][0]
c.pop("livenessProbe")
c["name"] = "walg"
c["command"] = ["/bin/bash", "-c", script]
c["env"] += [
    {"name": "RECOVERY_TARGET_NAME", "value": ""},
    {"name": "BACKUP_NAME", "value": "LATEST"},
]
c["volumeMounts"] += [{"name": "restore", "mountPath": "/restore"}]
c["resources"] = {
    "requests": {"cpu": "500m", "memory": "512Mi"},
    "limits": {"cpu": "600m", "memory": "600Mi"},
}
pod["volumes"] += [{"name": "restore", "emptyDir": {"sizeLimit": "4Gi"}}]
pod["restartPolicy"] = "Never"
job = {
    "apiVersion": "batch/v1",
    "kind": "Job",
    "metadata": {
        "name": "cvat-postgres-walg-restore-drill-1222",
        "namespace": "ihv-cenic",
        "labels": {
            "app.kubernetes.io/name": "cvat-postgres-walg",
            "app.kubernetes.io/component": "restore-drill",
        },
    },
    "spec": {
        "backoffLimit": 0,
        "activeDeadlineSeconds": 1800,
        "ttlSecondsAfterFinished": 86400,
        "template": {
            "metadata": {
                "labels": {
                    "app.kubernetes.io/name": "cvat-postgres-walg",
                    "app.kubernetes.io/component": "restore-drill",
                }
            },
            "spec": pod,
        },
    },
}
sys.stdout.write(yaml.safe_dump(job, sort_keys=False))
