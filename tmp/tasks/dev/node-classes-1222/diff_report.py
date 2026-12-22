"""Compare the profile lists of two checkouts, and name the consumers whose lists change.

Usage: python diff_report.py OLD_ROOT NEW_ROOT > diff-1222.md

The consumer index comes from NEW_ROOT. A Deployment, StatefulSet, or database Cluster
restarts its Pods when its list changes. A CronJob takes the list at its next run. A
ConfigMap list reaches its Pods at their next restart or Job placement.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

REGISTRY = Path("k8s/config/cluster-node-exclusions.json")
RESTARTS = {"Deployment", "StatefulSet", "Cluster", "postgresql", "DaemonSet"}


def short(host: str) -> str:
    """Return the first label of a hostname."""
    return host.split(".")[0]


def main() -> int:
    """Print the Markdown report."""
    old_root, new_root = Path(sys.argv[1]), Path(sys.argv[2])
    old = json.loads((old_root / REGISTRY).read_text())
    new = json.loads((new_root / REGISTRY).read_text())
    index = json.loads(
        subprocess.check_output(
            [str(new_root / ".venv/bin/python"), "-m", "k8s.nodes.live_drift", "index"],
            cwd=new_root,
        )
    )
    changed = set()
    print("# Node class list diff, December 22\n")
    print("## Profile list changes\n")
    print("| Profile | Hosts before | Hosts after | Added | Removed |")
    print("| --- | --- | --- | --- | --- |")
    for profile, before in old["profiles"].items():
        after = new["profiles"][profile]
        added = sorted(set(after) - set(before))
        removed = sorted(set(before) - set(after))
        if added or removed:
            changed.add(profile)
        print(
            f"| `{profile}` | {len(before)} | {len(after)} | "
            f"{', '.join(short(h) for h in added) or '-'} | "
            f"{', '.join(short(h) for h in removed) or '-'} |"
        )
    print("\n## Consumers whose list changes\n")
    print("| Kind | Namespace | Name | Changed profiles | Effect |")
    print("| --- | --- | --- | --- | --- |")
    for consumer in sorted(
        index["consumers"], key=lambda c: (c["kind"] not in RESTARTS, c["kind"], c["name"])
    ):
        hit = [p for p in consumer["profiles"] if p in changed]
        if not hit:
            continue
        kind = consumer["kind"]
        if kind in RESTARTS:
            effect = "restarts its Pods at apply"
        elif kind == "CronJob":
            effect = "next run"
        else:
            effect = "next Pod start or Job placement"
        print(
            f"| {kind} | {consumer['namespace']} | `{consumer['name']}` | "
            f"{', '.join(hit)} | {effect} |"
        )
    if index.get("unchecked"):
        print("\n## Targets without a lasting object\n")
        for item in index["unchecked"]:
            print(f"- `{item}`" if isinstance(item, str) else f"- `{json.dumps(item)}`")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
