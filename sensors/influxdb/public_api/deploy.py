"""Deploy reviewed public API source with a content-addressed ConfigMap rollout."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess

import yaml

ROOT = Path(__file__).resolve().parent


def deployment_objects() -> list[dict]:
    """Bind the exact reviewed Python files to an immutable deployment revision."""
    sources = {
        name: (ROOT / name).read_text()
        for name in ("query.py", "server.py", "decoded_measurements.py")
    }
    sources["sensor_notebook_sources.py"] = (
        ROOT.parent / "sensor_notebook_sources.py"
    ).read_text()
    for name in ("matric_response.py", "public_quality.py", "public_readings.py"):
        sources[name] = (ROOT.parent / name).read_text()
    sources["device_block_map.json"] = (
        ROOT.parents[1] / "data/device_block_map.json"
    ).read_text()
    digest = hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()[:16]
    name = f"ihv-influx-public-api-{digest}"
    config = {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {"name": name, "namespace": "nrp-thingsboard"},
        "immutable": True,
        "data": sources,
    }
    objects = list(yaml.safe_load_all((ROOT / "deployment.yaml").read_text()))
    objects[0]["spec"]["template"]["spec"]["volumes"][0]["configMap"]["name"] = name
    return [config, *objects]


def main() -> None:
    """Validate and apply the immutable source and its maintained Kubernetes objects."""
    payload = json.dumps({"apiVersion": "v1", "kind": "List", "items": deployment_objects()})
    for options in (["--dry-run=server"], []):
        subprocess.run(
            ["kubectl", "apply", *options, "-f", "-"], input=payload, text=True, check=True
        )


if __name__ == "__main__":
    main()
