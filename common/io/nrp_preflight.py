"""Check rendered tenant objects locally before authorization and server dry-run."""

import base64
import hashlib
import json
import re
import sys
from decimal import Decimal
from typing import Any

# NRP preflight
# https://nrp.ai/documentation/userdocs/start/policies/
# SDSC's nrp-nautilus preflight supplies the additional tenant guardrails.
_NRP_BATCH = ("Job", "CronJob")
_NRP_SERVICES = ("Deployment", "StatefulSet", "ReplicaSet")
_NRP_ARTIFACTS = (
    ".gz",
    ".tgz",
    ".tar",
    ".zip",
    ".xz",
    ".zst",
    ".bz2",
    ".whl",
    ".safetensors",
    ".ckpt",
    ".onnx",
    ".pt",
    ".parquet",
    ".log",
)


def _nrp_quantity(value: Any) -> Decimal | None:
    """Read a positive Kubernetes quantity without binary float rounding."""

    match = re.fullmatch(
        r"\+?((?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,2})?)"
        r"([KMGTPE]i|[numkMGTPE]?)",
        str(value),
    )
    if not match:
        return None
    number, unit = match.groups()
    if unit.endswith("i"):
        factor = Decimal(1024) ** (1 + "KMGTPE".index(unit[0]))
    elif unit:
        factor = Decimal(1000) ** ("num kMGTPE".index(unit) - 3)
    else:
        factor = Decimal(1)
    amount = Decimal(number) * factor
    return amount if 0 < amount < 2**63 else None


_NRP_IDLE_JOB = re.compile(
    r"\bsleep\s+inf(?:inity)?\b|\btail\s+(?:-f|--follow)\s+/dev/null\b"
    r"|(?:^|[;&|\n]| -[a-z]*c )\s*(?:exec\s+)?(?:/\S*/)?sleep\s+[^\s;&|]+"
    r"\s*;?\s*(?:#[^\n]*\s*)?$"
    r"|\bwhile\s+(?:true|:)\s*;?\s*do\s+sleep\s+\S+\s*;?\s*done\b",
    re.IGNORECASE,
)


class _NRPPolicy:
    """Collect fixed messages indexed by field, never by user-supplied values."""

    def __init__(self) -> None:
        self.blocks: list[str] = []
        self.warnings: list[str] = []
        self.families: dict[tuple[str, str, str], int] = {}

    def resources(
        self, container: dict[str, Any], path: str, kind: str, many: bool
    ) -> dict[str, Decimal]:
        """Check requests and limits, returning the capacity of this container."""

        resources = container.get("resources") or {}
        requests = resources.get("requests") or {}
        limits = resources.get("limits") or {}
        usage = {"gpu": Decimal(0)}
        for key in ("cpu", "memory", "ephemeral-storage"):
            if key == "ephemeral-storage" and key not in requests and key not in limits:
                continue
            request = _nrp_quantity(requests.get(key))
            limit = _nrp_quantity(limits.get(key))
            for side, values, amount in (
                ("requests", requests, request),
                ("limits", limits, limit),
            ):
                if amount is None:
                    advisory = (
                        kind == "Pod"
                        or key == "ephemeral-storage"
                        or (side == "limits" and key == "cpu")
                    )
                    issues = (
                        self.warnings
                        if advisory and key not in values and not many
                        else self.blocks
                    )
                    issues.append(f"{path} needs a positive resources.{side}.{key}")
            usage[key] = limit or request or Decimal(0)
            if not request or not limit:
                continue
            if limit < request:
                self.blocks.append(f"{path} {key} limit is below its request")
            elif many and limit != request:
                self.blocks.append(
                    f"{path} {key} request and limit must be equal above 100 pods"
                )
            elif kind not in _NRP_SERVICES and limit * 5 > request * 6:
                issues = self.warnings if key == "ephemeral-storage" else self.blocks
                issues.append(f"{path} keep the {key} limit within 20% of its request")

        for key in requests.keys() | limits.keys():
            if key in ("nvidia.com/gpu", "amd.com/gpu") or key.startswith("nvidia.com/mig-"):
                count = _nrp_quantity(limits.get(key, requests.get(key)))
                if (
                    count is None
                    or count % 1
                    or (key in requests and _nrp_quantity(requests[key]) != count)
                ):
                    self.blocks.append(f"{path} use matching whole GPU quantities")
                elif kind in _NRP_SERVICES:
                    self.blocks.append(f"{path} use a Job for GPU work")
                else:
                    usage["gpu"] += count
        return usage

    def settings(self, doc: dict[str, Any], kind: str) -> None:
        """Measure decoded content and reject archives without unpacking user data."""

        size = 0
        for field in ("data", "binaryData", "stringData"):
            encoded = field == "binaryData" or (kind == "Secret" and field == "data")
            for key, value in (doc.get(field) or {}).items():
                raw = base64.b64decode(value, validate=True) if encoded else value.encode()
                size += len(raw)
                name = key.lower()
                archive = raw.startswith((b"\x1f\x8b", b"PK\x03\x04", b"\xfd7zXZ", b"BZh"))
                if kind == "ConfigMap" and not encoded and raw.startswith((b"H4sI", b"UEsDB")):
                    archive = True
                source = name in ("dockerfile", "containerfile", "__init__.py", "setup.py")
                if kind == "Secret" and name.endswith((".py", ".sh", ".js", ".rb")):
                    source = True
                if archive or source or name.endswith(_NRP_ARTIFACTS):
                    self.blocks.append(
                        f"{kind} move code and archives into an image or storage"
                    )
                    return
        if size > 256 * 1024:
            self.blocks.append(f"{kind} exceeds 256 KiB. Move large payloads to storage")
        elif size > 113 * 1024:
            self.warnings.append(
                f"{kind} exceeds 113 KiB. Verify only essential settings or credentials remain"
            )
        meta = doc.get("metadata") or {}
        name = meta.get("name", "")
        stem = re.sub(r"[-_.](?:(?:part|chunk)[-_.]?)?\d+$", "", name)
        if stem != name:
            group = (kind, meta.get("namespace", ""), stem)
            previous = self.families.get(group, 0)
            self.families[group] = previous + size
            if 0 < previous <= 256 * 1024 < previous + size:
                self.blocks.append(f"{kind} move split payloads to storage")

    def scheduling(self, pod: dict[str, Any], kind: str) -> None:
        """Keep scheduling with the cluster and avoid host-level privileges."""

        for field in ("nodeName", "hostPID", "hostNetwork", "hostIPC"):
            if pod.get(field):
                self.blocks.append(f"{kind} remove {field} for tenant workloads")
        if any("hostPath" in volume for volume in pod.get("volumes") or []):
            self.blocks.append(f"{kind} replace hostPath with tenant storage")
        if pod.get("priorityClassName", "") not in (
            "",
            "armada-default",
            "owner-no-preempt",
            "opportunistic",
            "opportunistic2",
        ):
            self.blocks.append(f"{kind} remove unsupported priorityClassName")
        for item in pod.get("tolerations") or []:
            key = item.get("key")
            if not key or key in (
                "nautilus.io/system",
                "nautilus.io/issue",
                "node-role.kubernetes.io/control-plane",
                "node-role.kubernetes.io/master",
            ):
                self.blocks.append(f"{kind} remove the unrestricted or protected toleration")
            elif key == "nautilus.io/reservation":
                self.warnings.append(f"{kind} verify group approval for this reservation")

    def inspect(self, doc: dict[str, Any], many: bool = False) -> None:
        """Inspect the embedded pod template, including its initialization steps."""

        kind = doc.get("kind")
        spec = doc.get("spec") or {}
        if kind == "List":
            items = doc["items"]
            jobs = [item.get("spec") or {} for item in items if item.get("kind") == "Job"]
            if len(jobs) > 400:
                self.blocks.append("Submit at most 400 Jobs at once")
                return
            count = sum(
                int(job.get("parallelism", 1)) for job in jobs if not job.get("suspend")
            )
            for item in items:
                self.inspect(item, many=count > 100 and item.get("kind") == "Job")
            return
        if not isinstance(kind, str) or not kind:
            self.blocks.append("Supply the Kubernetes object kind")
        if kind in ("Secret", "ConfigMap"):
            self.settings(doc, kind)
        if kind == "DaemonSet":
            self.blocks.append("DaemonSet is unavailable to tenants. Use a Job or Deployment")
        if kind == "Service" and spec.get("type") in ("NodePort", "LoadBalancer"):
            self.blocks.append("Use a ClusterIP Service and an Ingress for public access")
        if kind not in ("Pod", *_NRP_BATCH, *_NRP_SERVICES):
            return
        if kind == "CronJob":
            if re.match(r"^\*(?:/[1-9])?\s", spec.get("schedule", "")):
                self.warnings.append("CronJob review intervals shorter than 10 minutes")
            spec = spec["jobTemplate"]["spec"]
        pod = spec if kind == "Pod" else spec["template"]["spec"]
        self.scheduling(pod, kind)
        count = int(spec.get("parallelism", spec.get("replicas", 1)))
        many = many or count > 100
        if count > 200:
            self.warnings.append(
                f"{kind} verify the namespace quota before launching over 200 pods"
            )
        totals = {"cpu": Decimal(0), "memory": Decimal(0), "gpu": Decimal(0)}
        peak = totals.copy()
        if not pod.get("containers"):
            self.blocks.append(f"{kind} needs a complete rendered pod spec")
        for field in ("initContainers", "containers"):
            for i, container in enumerate(pod.get(field) or []):
                path = f"{kind}.{field}[{i}]"
                if (container.get("securityContext") or {}).get("privileged"):
                    self.blocks.append(f"{path} remove privileged mode")
                if any(
                    e.get("name") == "CUDA_VISIBLE_DEVICES" for e in container.get("env") or []
                ):
                    self.blocks.append(f"{path} remove CUDA_VISIBLE_DEVICES and request GPUs")
                if kind in _NRP_BATCH:
                    command = (container.get("command") or []) + (container.get("args") or [])
                    if _NRP_IDLE_JOB.search(" ".join(command)):
                        self.blocks.append(
                            f"{path} Job must finish without an idle loop or final sleep"
                        )
                usage = self.resources(container, path, kind, many)
                # A normal init step ends before the next starts. Native sidecars persist.
                for key in totals:
                    amount = totals[key] + usage[key]
                    peak[key] = max(peak[key], amount)
                    if field == "containers" or container.get("restartPolicy") == "Always":
                        totals[key] = amount
        if kind == "Pod" and (
            peak["cpu"] > 16 or peak["memory"] > 32 * 2**30 or peak["gpu"] > 2
        ):
            self.blocks.append("Pod exceeds 16 CPUs, 32 GiB or 2 GPUs. Use a Job")


def manifest_report(doc: dict[str, Any]) -> _NRPPolicy:
    """Reject malformed workload shapes without exposing conversion exceptions."""

    report = _NRPPolicy()
    try:
        report.inspect(doc)
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        report.blocks.append("Supply a complete rendered Kubernetes object")
    return report


def check_manifest(doc: dict[str, Any]) -> list[str]:
    """Return blockers only. A clean report still requires authorization and admission."""

    return manifest_report(doc).blocks


def manifest_warnings(doc: dict[str, Any]) -> list[str]:
    """Return advisory checks requiring operator review."""

    return manifest_report(doc).warnings


def job_fingerprint(doc: dict[str, Any]) -> str:
    """Identify the exact reviewed object regardless of JSON formatting."""

    return hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()


def preview_failed(returncode: int, stderr: str) -> bool:
    """Stop on warnings even with a client that returned zero."""

    return bool(returncode or re.search(r"(?im)^\s*warning:", stderr))


def read_rendered(text: str) -> dict[str, Any] | None:
    """Read one rendered object or List, or the objects of a multi-document render.

    For a file of several documents, `kubectl create --dry-run=client -o json` prints one
    object after the other. Two or more objects become one List. Other input gives None.
    """

    decoder = json.JSONDecoder()
    items: list[Any] = []
    index = _skip_json_space(text, 0)
    try:
        while index < len(text):
            item, index = decoder.raw_decode(text, index)
            items.append(item)
            index = _skip_json_space(text, index)
    except (ValueError, RecursionError):
        return None
    if not items or not all(isinstance(item, dict) for item in items):
        return None
    if len(items) == 1:
        return items[0]
    return {"apiVersion": "v1", "kind": "List", "items": items}


def _skip_json_space(text: str, index: int) -> int:
    """Return the index of the first character after JSON whitespace."""

    while index < len(text) and text[index] in " \t\n\r":
        index += 1
    return index


def preflight_main() -> int:
    """Read one rendered object, List, or object stream from stdin; report fixed messages."""

    doc = read_rendered(sys.stdin.read())
    if doc is None:
        print("BLOCK Supply a rendered JSON object or List on stdin", file=sys.stderr)
        return 1
    report = manifest_report(doc)
    for message in report.warnings:
        print(f"WARN {message}", file=sys.stderr)
    for message in report.blocks:
        print(f"BLOCK {message}", file=sys.stderr)
    if doc.get("kind") == "Job" and not report.blocks:
        print(job_fingerprint(doc))
    return int(bool(report.blocks))


# End NRP preflight


if __name__ == "__main__":
    raise SystemExit(preflight_main())
