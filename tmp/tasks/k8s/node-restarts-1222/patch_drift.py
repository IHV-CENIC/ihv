"""Write a JSON patch that brings the drifted host lists of one live object to the registry.

Usage: python patch_drift.py DRIFT_JSON KIND NAMESPACE NAME > patch.json

The patch changes only the lists that the drift report names: a ``kubernetes.io/hostname``
``NotIn`` list or a ``*_AVOID_NODES`` value whose hosts equal the registry list less the
missing hosts plus the extra hosts. Each replace follows a test of the current value, so the
API server refuses the patch when the list changed after we read it.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from typing import Any

from k8s.nodes.cluster_node_exclusions import MANIFEST, load_manifest

AVOID_SUFFIX = "_AVOID_NODES"


def _pointer(parts: list[str | int]) -> str:
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def _hosts(csv: str) -> frozenset[str]:
    return frozenset(item.strip() for item in csv.split(",") if item.strip())


def patch_ops(live: dict[str, Any], targets: dict[frozenset[str], list[str]]) -> list[dict]:
    """Return test and replace operations for each list whose hosts are a key of targets."""
    ops: list[dict] = []

    def walk(value: Any, path: list[str | int]) -> None:
        if isinstance(value, dict):
            if (
                value.get("key") == "kubernetes.io/hostname"
                and value.get("operator") == "NotIn"
            ):
                hosts = frozenset(value.get("values") or [])
                if hosts in targets:
                    where = _pointer([*path, "values"])
                    ops.append({"op": "test", "path": where, "value": value["values"]})
                    ops.append({"op": "replace", "path": where, "value": targets[hosts]})
                return
            name, setting = value.get("name"), value.get("value")
            if (
                isinstance(name, str)
                and name.endswith(AVOID_SUFFIX)
                and isinstance(setting, str)
            ):
                if _hosts(setting) in targets:
                    where = _pointer([*path, "value"])
                    ops.append({"op": "test", "path": where, "value": setting})
                    ops.append(
                        {
                            "op": "replace",
                            "path": where,
                            "value": ",".join(targets[_hosts(setting)]),
                        }
                    )
                return
            for key, item in value.items():
                if not path and key in {"metadata", "status"}:
                    continue
                walk(item, [*path, key])
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, [*path, index])

    walk(live, [])
    return ops


def main() -> int:
    drift_path, kind, namespace, name = sys.argv[1:5]
    profiles = load_manifest(MANIFEST)["profiles"]
    entries = [
        e
        for e in json.loads(Path(drift_path).read_text())["drift"]
        if (e["kind"], e["namespace"], e["name"]) == (kind, namespace, name)
    ]
    targets = {}
    for entry in entries:
        want = profiles[entry["profile"]]
        live_set = (frozenset(want) - set(entry["missing_hosts"])) | set(entry["extra_hosts"])
        targets[live_set] = list(want)
    resource = {"Cluster": "cluster.postgresql.cnpg.io"}.get(kind, kind.lower())
    live = json.loads(
        subprocess.run(
            [
                "kubectl",
                "--context",
                "nautilus",
                "-n",
                namespace,
                "get",
                resource,
                name,
                "-o",
                "json",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    ops = patch_ops(live, targets)
    replaced = len(ops) // 2
    print(json.dumps(ops))
    print(f"{kind}/{name}: {len(entries)} drifted lists, {replaced} replaced", file=sys.stderr)
    return 0 if replaced >= len(targets) else 1


if __name__ == "__main__":
    sys.exit(main())
