"""Check mirror completion, lease removal, and alert recovery; save evidence."""

import argparse
import json
import subprocess
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    """Read explicit resources and save recovery evidence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--lease", required=True)
    parser.add_argument("--cronjob", action="append", required=True)
    parser.add_argument("--bridge-namespace", required=True)
    parser.add_argument("--bridge-cronjob", required=True)
    parser.add_argument(
        "--alert-resource",
        action="append",
        required=True,
        help="Exact alert resource name from the bridge state",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    options = parser.parse_args(argv)
    root = options.output_dir
    root.mkdir(parents=True, exist_ok=True)
    name = options.job

    def kubectl(namespace, *args):
        return subprocess.check_output(
            ["kubectl", "--request-timeout=20s", "-n", namespace, *args],
            text=True,
            stderr=subprocess.PIPE,
        )

    job = json.loads(kubectl(options.namespace, "get", "job", name, "-o", "json"))
    if job.get("status", {}).get("succeeded") != 1:
        raise ValueError("Mirror is not complete")
    (root / "mirror-final.json").write_text(json.dumps(job, indent=2))
    for container in ["sync", "release-lease-lock"]:
        logs = kubectl(options.namespace, "logs", "job/" + name, "-c", container)
        (root / f"mirror-final-{container}.log").write_text(logs)
        print(container, "\n".join(logs.splitlines()[-3:]))
    lease = kubectl(
        options.namespace, "get", "lease", options.lease, "--ignore-not-found", "-o", "json"
    )
    if lease.strip():
        raise ValueError("Mirror lease still exists")
    print("Mirror lease released")
    cronjobs = json.loads(
        kubectl(
            options.namespace,
            "get",
            "cronjob",
            *options.cronjob,
            "-o",
            "json",
        )
    )
    (root / "cronjobs-final.json").write_text(json.dumps(cronjobs, indent=2))
    for cj in cronjobs.get("items", [cronjobs]):
        print(cj["metadata"]["name"], cj["status"].get("lastSuccessfulTime"))
    bridge = json.loads(
        kubectl(
            options.bridge_namespace, "get", "cronjob", options.bridge_cronjob, "-o", "json"
        )
    )
    state = json.loads(bridge["metadata"]["annotations"]["ihv-cenic.org/failure-alert-state"])
    (root / "bridge-final-state.json").write_text(json.dumps(state, indent=2))
    resources = state.get("slack", {}).get("resources", {})
    for resource_name in options.alert_resource:
        identity = [options.namespace, "prometheus-alert", resource_name]
        key = json.dumps(identity, separators=(",", ":"))
        value = resources.get(key, {})
        if (
            value.get("namespace") != options.namespace
            or value.get("resource_type") != "prometheus-alert"
            or value.get("resource_name") != resource_name
            or value.get("status") != "ok"
        ):
            raise ValueError(f"Alert recovery is absent or pending: {resource_name}")
        print("Slack", resource_name, value["status"], value["last_seen_at"])
    print("RECOVERY_VERIFIED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
