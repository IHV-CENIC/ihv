"""Check cached kubectl OIDC access without opening a browser or retaining credentials."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile


def main(argv: list[str] | None = None) -> int:
    """Use a private temporary kubeconfig for one explicit job read."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--job", required=True)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args(argv)
    config = json.loads(
        subprocess.check_output(
            ["kubectl", "config", "view", "--minify", "--raw", "-o", "json"], text=True
        )
    )
    for user in config["users"]:
        plugin = user["user"].get("exec", {})
        if plugin.get("command") != "kubectl" or plugin.get("args", [])[:2] != [
            "oidc-login",
            "get-token",
        ]:
            parser.error("The active user must use kubectl oidc-login get-token")
        plugin["args"].extend(["--skip-open-browser", "--authentication-timeout-sec=5"])
    with tempfile.TemporaryDirectory(prefix="ihv-cached-login-") as directory:
        path = Path(directory) / "kubeconfig.json"
        with os.fdopen(
            os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
        ) as stream:
            json.dump(config, stream)
        result = subprocess.run(
            [
                "kubectl",
                "--request-timeout=10s",
                "-n",
                options.namespace,
                "get",
                "job",
                options.job,
                "-o",
                "json",
            ],
            env=dict(os.environ, KUBECONFIG=str(path)),
            capture_output=True,
            text=True,
        )
    if result.returncode:
        print("Cached Kubernetes login is unavailable. No browser was opened.")
    else:
        job = json.loads(result.stdout)
        options.output.parent.mkdir(parents=True, exist_ok=True)
        options.output.write_text(result.stdout)
        print("Kubernetes access restored:", json.dumps(job.get("status", {})))
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
