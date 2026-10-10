"""Deploy the verified report-admission image while preserving live instance settings."""

import argparse
import json
from pathlib import Path
import subprocess
from typing import Any

import yaml

from ingestion.dagster.diagnostics.instance_configmap import (
    instance_patch,
    load_instance_configmap,
)


def k(*args: str) -> str:
    return subprocess.check_output(
        ["kubectl", "-n", "ihv-cenic", *args], text=True, timeout=60
    )


def get(kind: str, name: str) -> dict[str, Any]:
    return json.loads(k("get", kind, name, "-o", "json"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-instance-configmap", required=True)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)
    try:
        cm = load_instance_configmap(get, args.expected_instance_configmap)
    except ValueError as error:
        parser.error(str(error))
    name = cm["metadata"]["name"]
    if args.check_only:
        print(json.dumps({"instance_configmap": name, "check_only": True}))
        return 0
    root = Path("tmp/task-admitted-queue")
    image = root.joinpath("release-image.txt").read_text().strip()
    root.joinpath("instance-before.json").write_text(json.dumps(cm, indent=2))
    settings = yaml.safe_load(cm["data"]["dagster.yaml"])
    assert settings["run_coordinator"]["class"] == "MediaReportRunCoordinator"
    settings["run_launcher"]["config"]["job_image"] = image
    patch = instance_patch(cm, yaml.safe_dump(settings, sort_keys=False))
    root.joinpath("instance-patch.json").write_text(json.dumps(patch))
    print(k("scale", "deployment/map-dagster-daemon", "--replicas=0"), flush=True)
    print(k("rollout", "status", "deployment/map-dagster-daemon", "--timeout=60s"), flush=True)
    print(
        k(
            "patch",
            "configmap",
            name,
            "--type=json",
            "--patch-file",
            str(root / "instance-patch.json"),
        ),
        flush=True,
    )
    print(
        k("set", "image", "deployment/map-dagster-webserver", "webserver=" + image), flush=True
    )
    print(
        k("rollout", "status", "deployment/map-dagster-webserver", "--timeout=60s"), flush=True
    )
    print(k("set", "image", "deployment/map-dagster-daemon", "daemon=" + image), flush=True)
    print(k("scale", "deployment/map-dagster-daemon", "--replicas=1"), flush=True)
    print(k("rollout", "status", "deployment/map-dagster-daemon", "--timeout=60s"), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
