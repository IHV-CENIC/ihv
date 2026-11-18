"""Run the read-only failure-log preview with the namespace S3 credentials."""

import base64
import json
import os
import subprocess

secret = json.loads(
    subprocess.check_output(
        ["kubectl", "-n", "ihv-cenic", "get", "secret", "s3-credentials", "-o", "json"]
    )
)["data"]
env = dict(os.environ)
for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
    env[name] = base64.b64decode(secret[name]).decode()
env["LOG_S3_ENDPOINT_URL"] = "https://s3-west.nrp-nautilus.io"
env["LOG_S3_BUCKET"] = "ihv-cenic"
env["LOG_S3_PREFIX"] = "_logs"
subprocess.run(
    [
        ".venv/bin/python",
        "-m",
        "k8s.failure_logging.failure_log_maintenance",
        "--retention-days",
        "90",
        "--output-dir",
        "tmp/task-failure-logging/live-preview",
    ],
    env=env,
    check=True,
)
