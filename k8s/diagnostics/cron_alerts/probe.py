"""Render a read-only Ceph and DNS probe from a CronJob snapshot."""

import argparse
import json
import subprocess
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    """Parse explicit inputs before collecting data or creating a job."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cronjobs", type=Path, required=True)
    parser.add_argument("--cronjob", required=True)
    parser.add_argument("--node", required=True)
    parser.add_argument("--image", required=True, help="Python image for the probe")
    parser.add_argument("--job", required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--apply", action="store_true", help="Create the rendered Job")
    options = parser.parse_args(argv)
    root = options.output_dir
    root.mkdir(parents=True, exist_ok=True)
    cronjobs = json.loads(options.cronjobs.read_text())
    items = cronjobs.get("items", [cronjobs])
    matches = [
        c
        for c in items
        if c["metadata"].get("name") == options.cronjob
        and c["metadata"].get("namespace") == options.namespace
    ]
    if len(matches) != 1:
        parser.error("Snapshot must contain exactly one matching namespace and CronJob")
    cj = matches[0]
    original = cj["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    code = (
        "import socket, pathlib\n"
        "print('api_dns', socket.gethostbyname('kubernetes.default.svc'), flush=True)\n"
        "print('ceph_entries', len(list(pathlib.Path('/data/IHV_UPLOAD').iterdir())), "
        "flush=True)\n"
    )
    spec = {
        "restartPolicy": "Never",
        "nodeSelector": {"kubernetes.io/hostname": options.node},
        "serviceAccountName": original["serviceAccountName"],
        "containers": [
            {
                "name": "probe",
                "image": options.image,
                "command": ["python", "-u", "-c", code],
                "resources": {
                    "requests": {"cpu": "100m", "memory": "128Mi"},
                    "limits": {"cpu": "120m", "memory": "128Mi"},
                },
                "volumeMounts": [{"name": "data", "mountPath": "/data", "readOnly": True}],
            }
        ],
        "volumes": [v for v in original["volumes"] if v["name"] == "data"],
    }
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": options.job,
            "namespace": options.namespace,
        },
        "spec": {
            "activeDeadlineSeconds": 180,
            "backoffLimit": 0,
            "ttlSecondsAfterFinished": 3600,
            "template": {"spec": spec},
        },
    }
    path = root / "probe.json"
    path.write_text(json.dumps(job))
    if options.apply:
        subprocess.run(
            ["kubectl", "--request-timeout=20s", "create", "-f", str(path)], check=True
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
