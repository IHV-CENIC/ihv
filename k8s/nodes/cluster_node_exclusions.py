"""Validate the workload-scoped cluster node exclusions, place Jobs by them, and review them.

The same registry gives each Job its excluded hosts at run time, writes the marked host lists
of our manifests, and reports the records whose review is due.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import date
import gzip
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = Path("k8s/config/cluster-node-exclusions.json")
MANIFEST = ROOT / REGISTRY
# A deployed Pod reads the list from the file that this variable names: the gzip archive in
# ConfigMap ihv-node-exclusions, which k8s/nodes/publish_node_exclusions.sh writes. A checkout
# reads MANIFEST.
REGISTRY_PATH_ENV = "IHV_NODE_EXCLUSIONS_PATH"
VALUES = re.compile(
    r"(?m)^(?P<indent> *)values:(?: \[\])? *# node-exclusions: "
    r"(?P<profile>[\w-]+)\n(?P<items>(?:(?P=indent)  - [^\n]+\n)*)"
)
CSV = re.compile(
    r"(?m)^(?P<prefix>.*(?:STEP_AVOID_NODES=|value: ))[^\n]*?"
    r" +# node-exclusions-csv: (?P<profile>[\w-]+)$"
)
# A TOML string array, such as a runner job Pod affinity inside Helm values.
TOML = re.compile(
    r"(?m)^(?P<prefix> *values = )\[[^\n]*\]"
    r" +# node-exclusions-toml: (?P<profile>[\w-]+)$"
)


_NAME = re.compile(r"[\w-]+")
_HOST = re.compile(r"[a-z0-9][a-z0-9.-]*")
_LABEL_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,61}[A-Za-z0-9])?")
_DNS_PART = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_EXCLUSION_KINDS = {"fault", "compatibility", "capacity"}
# GPU feature discovery label with the memory of each node's GPU model in MiB.
_GPU_MEMORY_LABEL = "nvidia.com/gpu.memory"
_NEEDS = {"gpu_memory_gib", "host_memory_gib", "runtime_minutes"}


def _label_key(value: str) -> bool:
    """Validate the qualified label names accepted by Kubernetes node affinity."""
    prefix, separator, name = value.rpartition("/")
    if not separator:
        name = value
    elif len(prefix) > 253 or not all(_DNS_PART.fullmatch(p) for p in prefix.split(".")):
        return False
    return bool(_LABEL_NAME.fullmatch(name))


def _int64(value: str) -> bool:
    """Accept the decimal text of a signed 64-bit integer, as a Gt or Lt selector needs."""
    return re.fullmatch(r"-?[0-9]+", value) is not None and -(2**63) <= int(value) < 2**63


def _schedulable(node: dict[str, Any]) -> bool:
    """Accept a node that reports Ready and that is not cordoned."""
    ready = any(
        condition.get("type") == "Ready" and condition.get("status") == "True"
        for condition in node.get("status", {}).get("conditions", [])
    )
    return ready and not node.get("spec", {}).get("unschedulable")


def _evidence(rule: dict[str, Any], interval: int) -> None:
    """Require dated evidence without treating expiry as permission to release a rule."""
    if not isinstance(rule.get("reason"), str) or not rule["reason"].strip():
        raise ValueError("Process policy requires a reason")
    evidence = rule.get("evidence")
    if (
        not isinstance(evidence, list)
        or not evidence
        or any(not isinstance(item, str) or not item.strip() for item in evidence)
    ):
        raise ValueError("Process policy requires evidence")
    try:
        reviewed = date.fromisoformat(rule["last_reviewed"])
        due = date.fromisoformat(rule["review_due"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("Process policy requires review dates") from error
    if not 0 < (due - reviewed).days <= interval:
        raise ValueError("Invalid process policy review window")


def _names(value: Any) -> bool:
    """Accept a non-empty list of unique process or phase names."""
    return (
        isinstance(value, list)
        and bool(value)
        and len(value) == len(set(map(str, value)))
        and all(isinstance(item, str) and _NAME.fullmatch(item) for item in value)
    )


def _rule_scope(rule: dict[str, Any], declared: list[str]) -> None:
    """Require declared phases and complete measured needs before a rule narrows scope.

    A rule without phases applies to every phase. A capacity exclusion records the
    phases it limits and the GPU or host memory and runtime that the phase needs, so
    a training limit cannot exclude evaluation on the same card.
    """
    if "phases" in rule and (
        not _names(rule["phases"]) or not set(rule["phases"]) <= set(declared)
    ):
        raise ValueError("Rule phases must be declared phases of their process")
    needs = rule.get("needs")
    if needs is not None and (
        not isinstance(needs, dict)
        or not needs
        or not set(needs) <= _NEEDS
        or any(
            isinstance(value, bool) or not isinstance(value, int | float) or value <= 0
            for value in needs.values()
        )
    ):
        raise ValueError("Rule needs must be positive measured amounts")
    if rule.get("kind") == "capacity" and (
        "phases" not in rule
        or needs is None
        or "runtime_minutes" not in needs
        or not {"gpu_memory_gib", "host_memory_gib"} & set(needs)
    ):
        raise ValueError("Capacity exclusion requires phases, memory and runtime needs")


def validate_process_policies(data: dict[str, Any]) -> None:
    """Reject unknown workloads, invalid capability selectors and undated exclusions."""
    policies = data.get("process_policies", {})
    if not isinstance(policies, dict):
        raise ValueError("Process policies must be an object")
    for process, policy in policies.items():
        if not _NAME.fullmatch(process) or not isinstance(policy, dict):
            raise ValueError("Invalid process policy")
        profiles = policy.get("profiles")
        if (
            not isinstance(profiles, list)
            or not profiles
            or any(profile not in data["profiles"] for profile in profiles)
            or len(profiles) != len(set(profiles))
        ):
            raise ValueError("Process policy requires known workload profiles")
        declared = policy.get("phases", [])
        if "phases" in policy and not _names(declared):
            raise ValueError("Process phases must be unique names")
        for field in ("requirements", "exclusions"):
            if not isinstance(policy.get(field), list):
                raise ValueError("Process policy requires requirements and exclusions")
            for rule in policy[field]:
                if not isinstance(rule, dict):
                    raise ValueError("Invalid process policy rule")
                _evidence(rule, data["review_interval_days"])
                _rule_scope(rule, declared)
        for rule in policy["exclusions"]:
            if rule.get("kind") not in _EXCLUSION_KINDS:
                raise ValueError(
                    "Process exclusion kind must be fault, compatibility or capacity"
                )
            if not isinstance(rule.get("hostname"), str) or not _HOST.fullmatch(
                rule["hostname"]
            ):
                raise ValueError("Invalid process exclusion hostname")
        for rule in policy["requirements"]:
            if not isinstance(rule.get("capability"), str) or not _NAME.fullmatch(
                rule["capability"]
            ):
                raise ValueError("Process requirement needs a capability name")
            selector = rule.get("selector")
            if not isinstance(selector, dict) or not isinstance(selector.get("key"), str):
                raise ValueError("Process capability requires a label selector")
            if set(selector) != {"key", "operator", "values"} or not _label_key(
                selector["key"]
            ):
                raise ValueError("Invalid capability selector key or fields")
            operator = selector["operator"]
            values = selector["values"]
            if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
                raise ValueError("Capability selector values must be strings")
            if operator in {"In", "NotIn"}:
                valid = bool(values) and all(
                    v == "" or _LABEL_NAME.fullmatch(v) for v in values
                )
            elif operator in {"Exists", "DoesNotExist"}:
                valid = not values
            elif operator in {"Gt", "Lt"}:
                valid = len(values) == 1 and _int64(values[0])
            else:
                valid = False
            if not valid:
                raise ValueError("Invalid capability selector operator or values")


def process_constraints(
    data: dict[str, Any], profiles: list[str], process: str | None, phase: str | None = None
) -> tuple[set[str], list[dict[str, Any]]]:
    """Resolve one process without broadening its exclusions to unrelated workloads.

    A named phase skips rules scoped to other phases. Without a phase, every rule
    applies, so a caller that does not name its phase keeps the strictest placement.
    """
    if process is None:
        if phase is not None:
            raise ValueError("A process phase requires a process policy")
        return set(), []
    policies = data.get("process_policies", {})
    if process not in policies:
        raise ValueError(f"Unknown process policy: {process}")
    policy = policies[process]
    if not set(policy["profiles"]).issubset(profiles):
        raise ValueError("Process policy requires its workload profiles")
    if phase is not None and phase not in policy.get("phases", []):
        raise ValueError(f"Unknown phase for process {process}: {phase}")

    def applies(rule: dict[str, Any]) -> bool:
        return phase is None or phase in rule.get("phases", [phase])

    return (
        {rule["hostname"] for rule in policy["exclusions"] if applies(rule)},
        [deepcopy(rule["selector"]) for rule in policy["requirements"] if applies(rule)],
    )


def matches_capabilities(labels: dict[str, str], selectors: list[dict[str, Any]]) -> bool:
    """Evaluate the same label expressions that Kubernetes receives for worker placement."""
    for selector in selectors:
        key, operator, values = selector["key"], selector["operator"], selector["values"]
        value = labels.get(key)
        if operator == "In" and value not in values:
            return False
        if operator == "NotIn" and value in values:
            return False
        if operator == "Exists" and key not in labels:
            return False
        if operator == "DoesNotExist" and key in labels:
            return False
        if operator in {"Gt", "Lt"}:
            if value is None or not _int64(value):
                return False
            if operator == "Gt" and int(value) <= int(values[0]):
                return False
            if operator == "Lt" and int(value) >= int(values[0]):
                return False
    return True


def _profile_names(value: Any, profiles: dict[str, Any]) -> bool:
    """Accept a non-empty list of unique known profile names."""
    return _names(value) and set(value) <= set(profiles)


def _validate_classes(data: dict[str, Any]) -> None:
    """Require a known class for each node, and holds exactly for the classes that use them.

    A class scope is "all" for every profile, "holds" for the profiles that each node record
    names, or a list of profiles.
    """
    classes = data["classes"]
    if not isinstance(classes, dict) or not classes:
        raise ValueError("Node classes must be a non-empty object")
    for name, spec in classes.items():
        if not _NAME.fullmatch(name) or not str(spec.get("description", "")).strip():
            raise ValueError(f"Node class requires a name and a description: {name}")
        scope = spec.get("avoided_by")
        if scope not in ("all", "holds") and not _profile_names(scope, data["profiles"]):
            raise ValueError(f"Node class scope must be all, holds or known profiles: {name}")
    for hostname, record in data["nodes"].items():
        names = record.get("classes")
        if not _names(names) or not set(names) <= set(classes):
            raise ValueError(f"Node record requires known classes: {hostname}")
        held = any(classes[name]["avoided_by"] == "holds" for name in names)
        if held != ("holds" in record):
            raise ValueError(f"Holds belong to a node of a holds class only: {hostname}")
        if held and not _profile_names(record["holds"], data["profiles"]):
            raise ValueError(f"Node holds must be known profiles: {hostname}")


def derive_profiles(data: dict[str, Any]) -> dict[str, list[str]]:
    """Return the hosts of each profile from the node classes.

    A host that stays keeps its place in the current list, and a new host follows in name
    order. Each manifest holds the list in order, so a reorder would restart its Pods.
    """
    wanted: dict[str, set[str]] = {profile: set() for profile in data["profiles"]}
    for hostname, record in data["nodes"].items():
        for name in record["classes"]:
            scope = data["classes"][name]["avoided_by"]
            if scope == "all":
                targets = list(wanted)
            elif scope == "holds":
                targets = record["holds"]
            else:
                targets = scope
            for profile in targets:
                wanted[profile].add(hostname)
    return {
        profile: [host for host in current if host in wanted[profile]]
        + sorted(wanted[profile] - set(current))
        for profile, current in data["profiles"].items()
    }


def read_json(path: Path) -> Any:
    """Read a JSON file, or the gzip archive of one when the path ends in .gz."""
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def load_manifest(path: Path | None = None) -> dict[str, Any]:
    """Read the registry and reject unsafe or incomplete entries.

    Args:
        path: The registry file. A path that ends in .gz holds the gzip archive that we
            publish to running Pods. Without a path, read the file that
            IHV_NODE_EXCLUSIONS_PATH names, or else MANIFEST.

    Returns:
        The validated registry.

    Raises:
        FileNotFoundError: If the file is missing, for example a Pod without the ConfigMap
            mount. Placement then stops, so that no Job starts without its exclusions.
        ValueError: If an entry is unsafe or incomplete.
    """
    if path is None:
        path = Path(os.environ.get(REGISTRY_PATH_ENV) or MANIFEST)
    data = read_json(path)
    if data["schema_version"] != 1 or not data["owner"].strip():
        raise ValueError("Registry requires schema version 1 and an owner")
    interval = data["review_interval_days"]
    if not isinstance(interval, int) or not 1 <= interval <= 90:
        raise ValueError("Review interval must be between 1 and 90 days")
    if "classes" in data:
        # The classes give the lists. Sync writes them to the file, which older readers use.
        _validate_classes(data)
        data["profiles"] = derive_profiles(data)
    referenced = set()
    for profile, nodes in data["profiles"].items():
        if not nodes or not _NAME.fullmatch(profile) or len(nodes) != len(set(nodes)):
            raise ValueError(f"Empty or invalid profile, or duplicate nodes: {profile}")
        referenced.update(nodes)
    if referenced != set(data["nodes"]):
        raise ValueError("Node records and profile references must match")
    for hostname, record in data["nodes"].items():
        if not _HOST.fullmatch(hostname):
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
    validate_process_policies(data)
    return data


def _constraints(
    registry: dict[str, Any],
    profiles: list[str],
    process: str | None,
    phase: str | None = None,
) -> tuple[set[str], list[dict[str, Any]]]:
    """Resolve workload and process restrictions once for all placement stages."""
    if not profiles or any(profile not in registry["profiles"] for profile in profiles):
        raise ValueError("At least one known node exclusion profile is required")
    excluded, requirements = process_constraints(registry, profiles, process, phase)
    for profile in profiles:
        excluded.update(registry["profiles"][profile])
    return excluded, requirements


def _job_requests_gpu(job: dict[str, Any]) -> bool:
    """Include NVIDIA product names, init containers and limit-only GPU reservations."""
    if job.get("kind") != "Job":
        return False
    pod = job["spec"]["template"]["spec"]
    return any(
        resource.startswith("nvidia.com/") and int(amount) > 0
        for container in [*pod.get("containers", []), *pod.get("initContainers", [])]
        for section in ("requests", "limits")
        for resource, amount in container.get("resources", {}).get(section, {}).items()
    )


def constrain_job_nodes(
    job: dict[str, Any],
    *,
    profiles: list[str],
    eligible_nodes: list[str] | None = None,
    avoid_nodes: list[str] | None = None,
    registry_path: Path | None = None,
    process: str | None = None,
    gpu_process: str | None = None,
    phase: str | None = None,
    gpu_memory_mib: int | None = None,
) -> dict[str, Any]:
    """AND registry exclusions and optional host pools with existing Job placement.

    Read policy on each call so a registry update applies to the next submission. Without
    registry_path, read the list that load_manifest selects for this process.
    Keep workload scopes explicit; registry review deadlines never release nodes.
    Apply gpu_process only to Jobs that reserve a GPU, independent of caller environment.
    The phase selects that process's phase-scoped rules and is checked even when a
    zero-GPU Job leaves the GPU process unused. A positive gpu_memory_mib, the memory need
    of the submitted scene, requires a GPU feature label of at least that many MiB under
    the same GPU scope. Zero or None adds no memory selector.
    """
    if gpu_memory_mib is not None and (
        isinstance(gpu_memory_mib, bool) or gpu_memory_mib < 0 or gpu_process is None
    ):
        raise ValueError("A GPU memory need must be a non-negative MiB count with gpu_process")
    registry = load_manifest(registry_path)
    if gpu_process is not None:
        if process is not None:
            raise ValueError("Select either process or gpu_process")
        process_constraints(registry, profiles, gpu_process, phase)
        if not _job_requests_gpu(job):
            gpu_process = phase = gpu_memory_mib = None
        process = gpu_process
    excluded, requirements = _constraints(registry, profiles, process, phase)
    if gpu_memory_mib:
        # Kubernetes Gt is strict, so a need of N MiB admits labels of N and above.
        requirements.append(
            {"key": _GPU_MEMORY_LABEL, "operator": "Gt", "values": [str(gpu_memory_mib - 1)]}
        )
    excluded.update(avoid_nodes or [])
    pool = sorted(set(eligible_nodes or []) - excluded)
    if eligible_nodes and not pool:
        raise ValueError("No eligible nodes remain after exclusions")
    for hostname in excluded | set(pool):
        if not _HOST.fullmatch(hostname):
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
    expressions.extend(requirements)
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
    registry_path: Path | None = None,
    process: str | None = None,
    phase: str | None = None,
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
        if _schedulable(node) and not has_accelerator:
            eligible.append(node["metadata"]["name"])
    if not eligible:
        raise ValueError("No ready CPU-only hosts in the current node inventory")
    return constrain_job_nodes(
        job,
        profiles=profiles,
        eligible_nodes=eligible,
        avoid_nodes=avoid_nodes,
        registry_path=registry_path,
        process=process,
        phase=phase,
    )


def discover_nodes(
    node_inventory: list[dict[str, Any]],
    *,
    profiles: list[str],
    process: str | None = None,
    phase: str | None = None,
    registry_path: Path | None = None,
) -> list[str]:
    """Select ready hosts through the same process policy used by worker placement."""
    registry = load_manifest(registry_path)
    excluded, requirements = _constraints(registry, profiles, process, phase)
    eligible = []
    for node in node_inventory:
        metadata = node["metadata"]
        if (
            _schedulable(node)
            and metadata["name"] not in excluded
            and matches_capabilities(metadata.get("labels", {}), requirements)
        ):
            eligible.append(metadata["name"])
    return sorted(set(eligible))


def render(text: str, profiles: dict[str, list[str]]) -> str:
    """Replace marked hostname values without changing other YAML content."""

    def not_in_nodes(profile: str) -> list[str]:
        # Kubernetes rejects a NotIn expression without values.
        nodes = profiles[profile]
        if not nodes:
            raise ValueError(f"Remove the hostname expression for empty profile: {profile}")
        return nodes

    def values(match: re.Match[str]) -> str:
        indent, profile = match["indent"], match["profile"]
        nodes = not_in_nodes(profile)
        header = f"{indent}values: # node-exclusions: {profile}\n"
        return header + "".join(f"{indent}  - {node}\n" for node in nodes)

    def csv(match: re.Match[str]) -> str:
        profile = match["profile"]
        nodes = ",".join(profiles[profile])
        # A YAML value must remain a string when the profile is empty.
        if not nodes and match["prefix"].endswith("value: "):
            nodes = '""'
        return f"{match['prefix']}{nodes} # node-exclusions-csv: {profile}"

    def toml(match: re.Match[str]) -> str:
        profile = match["profile"]
        nodes = not_in_nodes(profile)
        array = ", ".join(json.dumps(node) for node in nodes)
        return f"{match['prefix']}[{array}] # node-exclusions-toml: {profile}"

    return TOML.sub(toml, CSV.sub(csv, VALUES.sub(values, text)))


def sync(
    data: dict[str, Any], root: Path, *, write: bool, manifest: Path | None = None
) -> list[str]:
    """Update marked files, or return paths whose generated values differ.

    With node classes, the registry file is a target too: its profile lists must equal the
    lists that load_manifest built from the classes. Without a manifest, use the registry
    under root. A gzip archive can be checked, not written.
    """
    changed = []
    if "classes" in data:
        path = manifest or root / REGISTRY
        if write and path.suffix == ".gz":
            raise ValueError("Write the registry file, not its gzip archive")
        stored = read_json(path)
        if stored["profiles"] != data["profiles"]:
            changed.append(str(path.relative_to(root) if path.is_relative_to(root) else path))
            if write:
                stored["profiles"] = data["profiles"]
                path.write_text(json.dumps(stored, indent=2, ensure_ascii=False) + "\n")
    for target in data["targets"]:
        path = root / target
        original = path.read_text()
        if not any(marker.search(original) for marker in (VALUES, CSV, TOML)):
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
    process_due = []
    for process, policy in data.get("process_policies", {}).items():
        for kind in ("requirements", "exclusions"):
            for rule in policy[kind]:
                if date.fromisoformat(rule["review_due"]) <= today:
                    process_due.append(
                        {
                            "process": process,
                            "profiles": policy["profiles"],
                            "rule_type": kind,
                            **rule,
                        }
                    )
    return {
        "as_of": today.isoformat(),
        "owner": data["owner"],
        "due": due,
        "process_due": process_due,
    }


def main() -> int:
    """Run the registry command and return a failing status for drift or due reviews."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("check", "sync", "review", "record", "constrain", "discover", "preflight"),
    )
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
    process_group = parser.add_mutually_exclusive_group()
    process_group.add_argument("--process", help="Optional named process policy")
    process_group.add_argument(
        "--gpu-process", help="Named policy for constrain Jobs that reserve NVIDIA GPUs"
    )
    parser.add_argument("--phase", help="Phase of the selected process policy")
    parser.add_argument(
        "--gpu-memory-mib", type=int, help="GPU memory need of the scene, for --gpu-process"
    )
    parser.add_argument("--node", help="Exact hostname for read-only preflight")
    parser.add_argument(
        "--decisions",
        type=Path,
        help="Review decisions JSON for record, as review_record says",
    )
    parser.add_argument("--write", action="store_true", help="Let record write the registry")
    args = parser.parse_args()
    if args.gpu_process and args.command != "constrain":
        parser.error("gpu-process requires constrain")
    if args.phase and not (args.process or args.gpu_process):
        parser.error("phase requires process or gpu-process")
    if args.gpu_memory_mib is not None and not args.gpu_process:
        parser.error("a GPU memory need requires gpu-process")

    def csv_nodes(value: str) -> list[str]:
        return [item.strip() for item in value.split(",") if item.strip()]

    if args.command == "record":
        # review_record imports this module, so it loads only for this command.
        from k8s.nodes.review_record import record

        if not args.decisions:
            parser.error("record requires --decisions")
        for line in record(args.manifest, args.decisions, root=args.root, write=args.write):
            print(line)
        return 0
    if args.command in {"discover", "preflight"}:
        inventory = json.load(sys.stdin)
        eligible = discover_nodes(
            inventory["items"],
            profiles=csv_nodes(args.profiles),
            process=args.process,
            phase=args.phase,
            registry_path=args.manifest,
        )
        if args.command == "preflight":
            if not args.node:
                parser.error("preflight requires --node")
            passed = args.node in eligible
            print(json.dumps({"node": args.node, "process": args.process, "eligible": passed}))
            return int(not passed)
        print(json.dumps({"process": args.process, "eligible_nodes": eligible}))
        return 0
    if args.command == "constrain":
        import yaml

        results = [
            constrain_job_nodes(
                job,
                profiles=csv_nodes(args.profiles),
                eligible_nodes=csv_nodes(args.eligible_nodes),
                avoid_nodes=csv_nodes(args.avoid_nodes),
                registry_path=args.manifest,
                process=args.process,
                gpu_process=args.gpu_process,
                gpu_memory_mib=args.gpu_memory_mib,
                phase=args.phase,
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
        return int(bool(report["due"] or report["process_due"]))
    changed = sync(data, args.root, write=args.command == "sync", manifest=args.manifest)
    for target in changed:
        print(target)
    return int(bool(changed) and args.command == "check")


if __name__ == "__main__":
    raise SystemExit(main())
