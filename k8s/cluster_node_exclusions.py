"""Validate, render, and review the workload-scoped cluster node exclusions."""

from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "k8s/config/cluster-node-exclusions.json"
VALUES = re.compile(
    r"(?m)^(?P<indent> *)values:(?: \[\])? *# node-exclusions: "
    r"(?P<profile>[\w-]+)\n(?P<items>(?:(?P=indent)  - [^\n]+\n)*)"
)
CSV = re.compile(
    r"(?m)^(?P<prefix>.*(?:STEP_AVOID_NODES=|value: ))[^\n]*?"
    r" +# node-exclusions-csv: (?P<profile>[\w-]+)$"
)


def load_manifest(path: Path) -> dict[str, Any]:
    """Read the registry and reject unsafe or incomplete entries."""
    data = json.loads(path.read_text())
    if data["schema_version"] != 1 or not data["owner"].strip():
        raise ValueError("Registry requires schema version 1 and an owner")
    interval = data["review_interval_days"]
    if not isinstance(interval, int) or not 1 <= interval <= 90:
        raise ValueError("Review interval must be between 1 and 90 days")
    referenced = set()
    for profile, nodes in data["profiles"].items():
        if not nodes or not re.fullmatch(r"[\w-]+", profile) or len(nodes) != len(set(nodes)):
            raise ValueError(f"Empty or invalid profile, or duplicate nodes: {profile}")
        referenced.update(nodes)
    if referenced != set(data["nodes"]):
        raise ValueError("Node records and profile references must match")
    for hostname, record in data["nodes"].items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", hostname):
            raise ValueError(f"Invalid hostname: {hostname}")
        if not record["reason"].strip() or not record["evidence"]:
            raise ValueError(f"Missing reason or evidence: {hostname}")
        due = date.fromisoformat(record["review_due"])
        if record["last_reviewed"] is not None:
            reviewed = date.fromisoformat(record["last_reviewed"])
            if not 0 < (due - reviewed).days <= interval:
                raise ValueError(f"Invalid review window: {hostname}")
    if len(data["targets"]) != len(set(data["targets"])):
        raise ValueError("Duplicate render targets")
    for target in data["targets"]:
        if Path(target).is_absolute() or ".." in Path(target).parts:
            raise ValueError(f"Invalid render target: {target}")
    return data


def render(text: str, profiles: dict[str, list[str]]) -> str:
    """Replace marked hostname values without changing other YAML content."""

    def values(match: re.Match[str]) -> str:
        indent, profile = match["indent"], match["profile"]
        nodes = profiles[profile]
        if not nodes:
            raise ValueError(f"Remove the hostname expression for empty profile: {profile}")
        header = f"{indent}values: # node-exclusions: {profile}\n"
        return header + "".join(f"{indent}  - {node}\n" for node in nodes)

    def csv(match: re.Match[str]) -> str:
        profile = match["profile"]
        nodes = ",".join(profiles[profile])
        # A YAML value must remain a string when the profile is empty.
        if not nodes and match["prefix"].endswith("value: "):
            nodes = '""'
        return f"{match['prefix']}{nodes} # node-exclusions-csv: {profile}"

    return CSV.sub(csv, VALUES.sub(values, text))


def sync(data: dict[str, Any], root: Path, *, write: bool) -> list[str]:
    """Update marked files, or return paths whose generated values differ."""
    changed = []
    for target in data["targets"]:
        path = root / target
        original = path.read_text()
        if not VALUES.search(original) and not CSV.search(original):
            raise ValueError(f"Render target has no exclusion markers: {target}")
        updated = render(original, data["profiles"])
        if updated != original:
            changed.append(target)
            if write:
                path.write_text(updated)
    return changed


def review(data: dict[str, Any], today: date) -> dict[str, Any]:
    """Report due records and their affected profiles without changing policy."""
    due = []
    for hostname, record in data["nodes"].items():
        if date.fromisoformat(record["review_due"]) <= today:
            due.append(
                {
                    "hostname": hostname,
                    **record,
                    "profiles": [
                        key for key, nodes in data["profiles"].items() if hostname in nodes
                    ],
                }
            )
    return {"as_of": today.isoformat(), "owner": data["owner"], "due": due}


def main() -> int:
    """Run the registry command and return a failing status for drift or due reviews."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "sync", "review"))
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    data = load_manifest(args.manifest)
    if args.command == "review":
        report = review(data, args.as_of)
        print(json.dumps(report, indent=2))
        return int(bool(report["due"]))
    changed = sync(data, args.root, write=args.command == "sync")
    for target in changed:
        print(target)
    return int(bool(changed) and args.command == "check")


if __name__ == "__main__":
    raise SystemExit(main())
