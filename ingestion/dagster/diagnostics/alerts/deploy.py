"""Deploy the verified alert image against the active Dagster instance."""

import argparse
import json
from pathlib import Path
import re
import subprocess
from typing import Any

from ingestion.dagster.diagnostics.instance_configmap import (
    instance_patch,
    load_instance_configmap,
)


PREFIX = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:"


def get(kind: str, name: str) -> dict[str, Any]:
    return json.loads(
        subprocess.check_output(
            ["kubectl", "get", kind, name, "-n", "ihv-cenic", "-o", "json"],
            text=True,
            timeout=60,
        )
    )


def patch(kind: str, name: str, operations: list[dict[str, Any]]) -> None:
    subprocess.run(
        [
            "kubectl",
            "patch",
            kind,
            name,
            "-n",
            "ihv-cenic",
            "--type=json",
            "-p",
            json.dumps(operations),
        ],
        check=True,
        timeout=60,
    )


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
    log = Path("tmp/alerts-20260910/dagster-build.log").read_text()
    match = re.search(
        r"^export MAP_DAGSTER_IMAGE=(" + re.escape(PREFIX) + r"[a-f0-9]{64})$", log, re.M
    )
    if not match:
        raise SystemExit("Build has not reported a verified immutable image")
    image = match[1]
    old = cm["data"]["dagster.yaml"]
    new = re.sub(re.escape(PREFIX) + r"[a-f0-9]{64}", image, old)
    assert new != old
    patch("configmap", name, instance_patch(cm, new))
    for deployment_name in ["map-dagster-webserver", "map-dagster-daemon"]:
        deployment = get("deployment", deployment_name)
        containers = deployment["spec"]["template"]["spec"]["containers"]
        assert len(containers) == 1 and containers[0]["image"].startswith(PREFIX)
        path = "/spec/template/spec/containers/0/image"
        patch(
            "deployment",
            deployment_name,
            [
                {"op": "test", "path": path, "value": containers[0]["image"]},
                {"op": "replace", "path": path, "value": image},
            ],
        )
    pins_path = Path("ingestion/deploy/runtime-images.env")
    source = pins_path.read_text()
    source, count = re.subn(
        r"^export MAP_DAGSTER_IMAGE=" + re.escape(PREFIX) + r"[a-f0-9]{64}$",
        lambda _match: "export MAP_DAGSTER_IMAGE=" + image,
        source,
        flags=re.M,
    )
    assert count == 1
    pins_path.write_text(source)
    Path("tmp/alerts-20260910/deployed-image.txt").write_text(image + "\n")
    print(image)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
