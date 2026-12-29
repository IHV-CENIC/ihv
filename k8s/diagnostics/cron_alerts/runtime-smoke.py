"""Render a failure-runtime smoke Job from a fresh probe manifest."""

import argparse
import json
import subprocess
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    """Parse explicit inputs before collecting data or creating a job."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", type=Path, required=True)
    parser.add_argument("--job", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--apply", action="store_true", help="Create the rendered Job")
    options = parser.parse_args(argv)
    root = options.output_dir
    root.mkdir(parents=True, exist_ok=True)
    job = json.loads(options.probe.read_text())
    job["metadata"]["name"] = options.job
    spec = job["spec"]["template"]["spec"]
    image = options.image
    spec["initContainers"] = [
        {
            "name": "install-runtime-scripts",
            "image": image,
            "command": ["sh", "-c"],
            "args": ["cp -R /opt/ihv-runtime/. /runtime/"],
            "resources": spec["containers"][0]["resources"],
            "volumeMounts": [{"name": "scripts", "mountPath": "/runtime"}],
        }
    ]
    spec["volumes"].append({"name": "scripts", "emptyDir": {}})
    container = spec["containers"][0]
    container["image"] = (
        "rclone/rclone:1.76.1@sha256:62dae32d3bf7a5d665b6bdb184ae8a154f94a4ef3481de0172d9f25768166134"
    )
    container["command"] = [
        "/scripts/k8s/failure_logging/run_with_rclone_failure_logging.sh",
        "sh",
        "-c",
        'test -r /data/IHV_UPLOAD && printf "runtime-entrypoint-ok\\n"',
    ]
    container["volumeMounts"].append(
        {"name": "scripts", "mountPath": "/scripts", "readOnly": True}
    )
    container["env"] = [{"name": "PERSIST_FAILURE_LOGS", "value": "0"}]
    path = root / "runtime-smoke.json"
    path.write_text(json.dumps(job))
    if options.apply:
        subprocess.run(
            ["kubectl", "--request-timeout=20s", "create", "-f", str(path)], check=True
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
