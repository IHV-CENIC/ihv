"""Validate, render, and review the workload-scoped cluster node exclusions."""

from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import re
import sys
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


def constrain_job_nodes(
    job: dict[str, Any],
    *,
    profiles: list[str],
    eligible_nodes: list[str] | None = None,
    avoid_nodes: list[str] | None = None,
    registry_path: Path = MANIFEST,
) -> dict[str, Any]:
    """AND registry exclusions and optional host pools with existing Job placement.

    Read policy on each call so a registry update applies to the next submission.
    Keep workload scopes explicit; registry review deadlines never release nodes.
    """
    registry = load_manifest(registry_path)
    if not profiles or any(profile not in registry["profiles"] for profile in profiles):
        raise ValueError("At least one known node exclusion profile is required")
    excluded = set(avoid_nodes or [])
    for profile in profiles:
        excluded.update(registry["profiles"][profile])
    pool = sorted(set(eligible_nodes or []) - excluded)
    if eligible_nodes and not pool:
        raise ValueError("No eligible nodes remain after exclusions")
    for hostname in excluded | set(pool):
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", hostname):
            raise ValueError(f"Invalid hostname: {hostname}")
    result = deepcopy(job)
    if result.get("kind") != "Job":
        return result
    pod = result["spec"]["template"]["spec"]
    if pod.get("nodeName"):
        raise ValueError("nodeName bypasses node affinity; use a node selector or pool")
    selected = pod.get("nodeSelector", {}).get("kubernetes.io/hostname")
    if selected in excluded or (selected and pool and selected not in pool):
        raise ValueError("Hostname selector has no eligible nodes under this policy")
    node_affinity = pod.setdefault("affinity", {}).setdefault("nodeAffinity", {})
    required = node_affinity.get("requiredDuringSchedulingIgnoredDuringExecution")
    if required is None:
        required = {"nodeSelectorTerms": [{"matchExpressions": []}]}
        node_affinity["requiredDuringSchedulingIgnoredDuringExecution"] = required
    else:
        terms = required["nodeSelectorTerms"]
        if not terms or any(
            not (term.get("matchExpressions") or term.get("matchFields")) for term in terms
        ):
            raise ValueError("Cannot expand empty node selector terms")
    terms = required["nodeSelectorTerms"]
    expressions = [
        {"key": "kubernetes.io/hostname", "operator": "NotIn", "values": sorted(excluded)}
    ]
    if pool:
        expressions.append({"key": "kubernetes.io/hostname", "operator": "In", "values": pool})
    for term in terms:
        term.setdefault("matchExpressions", []).extend(deepcopy(expressions))
    return result


def constrain_cpu_job_nodes(
    job: dict[str, Any],
    *,
    profiles: list[str],
    node_inventory: list[dict[str, Any]],
    avoid_nodes: list[str] | None = None,
    registry_path: Path = MANIFEST,
) -> dict[str, Any]:
    """Place CPU work on ready hosts without accelerators, retaining health exclusions.

    Supply a current node inventory at submission time. Zero allocatable GPUs still
    identify an accelerator host: a failed device plugin must not turn it into a bulk
    staging target. Hardware placement is scoped to this Job, not a global exclusion.
    """
    if job.get("kind") != "Job":
        raise ValueError("CPU-only placement requires a Job")

    def accelerator_resource(name: str) -> bool:
        return "gpu" in name.lower() or "/mig-" in name.lower()

    pod = job["spec"]["template"]["spec"]
    for container in [*pod.get("containers", []), *pod.get("initContainers", [])]:
        allocation = container.get("resources", {})
        if allocation.get("claims"):
            raise ValueError("CPU-only placement cannot reserve accelerator resource claims")
        for target in ("requests", "limits"):
            resources = allocation.get(target, {})
            if any(
                accelerator_resource(key) and int(value) > 0
                for key, value in resources.items()
            ):
                raise ValueError("CPU-only placement conflicts with accelerator resources")

    eligible = []
    for node in node_inventory:
        status = node.get("status", {})
        labels = node["metadata"].get("labels", {})
        resources = {**status.get("capacity", {}), **status.get("allocatable", {})}
        has_accelerator = (
            any(accelerator_resource(key) for key in resources)
            or labels.get("nvidia.com/gpu.present") == "true"
            or bool(labels.get("nvidia.com/gpu.product"))
            or labels.get("feature.node.kubernetes.io/pci-10de.present") == "true"
        )
        ready = any(
            condition.get("type") == "Ready" and condition.get("status") == "True"
            for condition in status.get("conditions", [])
        )
        if ready and not node.get("spec", {}).get("unschedulable") and not has_accelerator:
            eligible.append(node["metadata"]["name"])
    if not eligible:
        raise ValueError("No ready CPU-only hosts in the current node inventory")
    return constrain_job_nodes(
        job,
        profiles=profiles,
        eligible_nodes=eligible,
        avoid_nodes=avoid_nodes,
        registry_path=registry_path,
    )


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
    parser.add_argument("command", choices=("check", "sync", "review", "constrain"))
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    parser.add_argument(
        "--profiles", default="dagster-runs", help="Comma-separated registry profiles"
    )
    parser.add_argument(
        "--eligible-nodes", default="", help="Optional comma-separated hostname pool"
    )
    parser.add_argument(
        "--avoid-nodes", default="", help="Additional run-local hostname exclusions"
    )
    args = parser.parse_args()
    if args.command == "constrain":
        import yaml

        def csv_nodes(value: str) -> list[str]:
            return [item.strip() for item in value.split(",") if item.strip()]

        results = [
            constrain_job_nodes(
                job,
                profiles=csv_nodes(args.profiles),
                eligible_nodes=csv_nodes(args.eligible_nodes),
                avoid_nodes=csv_nodes(args.avoid_nodes),
                registry_path=args.manifest,
            )
            for job in yaml.safe_load_all(sys.stdin)
            if job is not None
        ]

        class ManifestDumper(yaml.SafeDumper):
            """Keep scripts readable and resource strings compatible with text checks."""

        def manifest_string(dumper: Any, value: str) -> Any:
            style = "|" if "\n" in value else None
            if value and (value[0].isdigit() or value.lower() in {"true", "false"}):
                style = '"'
            return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)

        ManifestDumper.add_representer(str, manifest_string)
        print(yaml.dump_all(results, Dumper=ManifestDumper, sort_keys=False), end="")
        return 0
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
