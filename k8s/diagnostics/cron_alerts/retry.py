"""Render a manual CronJob retry after checking its image and optional lease."""

import argparse
import datetime
import json
import subprocess
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    """Parse explicit inputs before collecting data or creating a job."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cronjob", required=True)
    parser.add_argument("--job", required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--expected-image", required=True)
    parser.add_argument("--runtime-container", default="install-runtime-scripts")
    parser.add_argument("--node", required=True)
    parser.add_argument("--lease", help="Require this lease to have expired")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--apply", action="store_true", help="Create the rendered Job")
    options = parser.parse_args(argv)
    root = options.output_dir
    root.mkdir(parents=True, exist_ok=True)

    def kubectl(*args):
        return subprocess.check_output(
            ["kubectl", "--request-timeout=20s", "-n", options.namespace, *args], text=True
        )

    name = options.cronjob
    cj = json.loads(kubectl("get", "cronjob", name, "-o", "json"))
    if cj.get("status", {}).get("active"):
        raise ValueError(f"{name} has an active job")
    spec = cj["spec"]["jobTemplate"]["spec"]
    pod = spec["template"]["spec"]
    runtime = next(c for c in pod["initContainers"] if c["name"] == options.runtime_container)
    if runtime["image"] != options.expected_image:
        raise ValueError("Runtime image does not match --expected-image")
    pod.setdefault("nodeSelector", {})["kubernetes.io/hostname"] = options.node
    if options.lease:
        lease = json.loads(kubectl("get", "lease", options.lease, "-o", "json"))
        s = lease["spec"]
        expiry = datetime.datetime.fromisoformat(
            s["renewTime"].replace("Z", "+00:00")
        ) + datetime.timedelta(seconds=s["leaseDurationSeconds"])
        if expiry >= datetime.datetime.now(datetime.UTC):
            raise ValueError("Lease has not expired")
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": options.job,
            "namespace": options.namespace,
            "annotations": {"cronjob.kubernetes.io/instantiate": "manual"},
            "ownerReferences": [
                {
                    "apiVersion": "batch/v1",
                    "kind": "CronJob",
                    "name": name,
                    "uid": cj["metadata"]["uid"],
                    "controller": True,
                    "blockOwnerDeletion": True,
                }
            ],
        },
        "spec": spec,
    }
    path = root / (name + "-retry.json")
    path.write_text(json.dumps(job))
    if options.apply:
        print(kubectl("create", "-f", str(path)).strip(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
