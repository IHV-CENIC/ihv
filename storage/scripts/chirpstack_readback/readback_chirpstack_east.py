"""Run complete East archive readback with two bounded, read-only Jobs at a time."""

from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from copy import deepcopy
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess
import time
from typing import Any
from uuid import uuid4

import yaml

from k8s.nodes.cluster_node_exclusions import constrain_job_nodes
from storage.scripts.chirpstack_readback.archive_readback import plan_batches, qualify_readback

_ROOT = Path(__file__).resolve().parents[3]
_TEMPLATE = _ROOT / "storage/k8s/chirpstack-archive-backup-east-readback.job.yaml"
_CODE = Path(__file__).with_name("archive_readback.py")
_CLAIM = "chirpstack-archive-backup-east"


def _save(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


def _isolation(pod: dict[str, Any]) -> None:
    if pod.get("automountServiceAccountToken") is not False or pod.get("initContainers"):
        raise ValueError("Readback must not use an API token or init containers")
    if len(pod["containers"]) != 1:
        raise ValueError("Readback must have one container")
    container = pod["containers"][0]
    if container.get("envFrom") or any("valueFrom" in e for e in container.get("env", [])):
        raise ValueError("Readback must not load credentials")
    volumes = {v["name"]: v for v in pod["volumes"]}
    if set(volumes) not in ({"archive"}, {"archive", "readback-input"}):
        raise ValueError("Readback volumes are invalid")
    if "readback-input" in volumes and volumes["readback-input"]["configMap"]["items"] != [
        {"key": "plan.json", "path": "plan.json"}
    ]:
        raise ValueError("Readback input must contain only the plan")
    if volumes["archive"]["persistentVolumeClaim"] != {"claimName": _CLAIM, "readOnly": True}:
        raise ValueError("Readback must mount only the East claim read-only")
    if any(m.get("readOnly") is not True for m in container["volumeMounts"]):
        raise ValueError("Readback mounts must be read-only")
    if "@sha256:" not in container["image"]:
        raise ValueError("Readback image must use an immutable digest")
    if any(
        container["resources"]["requests"].get(key)
        != container["resources"]["limits"].get(key)
        or not container["resources"]["requests"].get(key)
        for key in ("cpu", "memory")
    ):
        raise ValueError("Readback CPU and memory requests and limits must match")


class _Cluster:
    def __init__(
        self,
        context: str,
        output: Path,
        eligible_nodes: list[str] | None = None,
        *,
        code_sha256: str,
    ) -> None:
        self.base = [
            "kubectl",
            "--context",
            context,
            "--request-timeout=20s",
            "-n",
            "ihv-cenic",
        ]
        self.output = output
        self.eligible_nodes = eligible_nodes
        self.code_sha256 = code_sha256

    def raw(self, args: list[str], data: dict[str, Any] | None = None) -> str:
        result = subprocess.run(
            self.base + args,
            input=json.dumps(data) if data else None,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode:
            error = self.output / ("api-error-" + uuid4().hex + ".log")
            error.write_text(result.stderr)
            raise RuntimeError(f"Kubernetes command failed. See {error}")
        return result.stdout

    def api(self, args: list[str], data: dict[str, Any] | None = None) -> dict[str, Any]:
        return json.loads(self.raw(args + ["-o", "json"], data))

    def configmap(self, plan_path: Path) -> str:
        payload = plan_path.read_bytes()
        name = "ihv-archive-readback-plan-" + hashlib.sha256(payload).hexdigest()
        desired = {
            "apiVersion": "v1",
            "kind": "ConfigMap",
            "metadata": {"name": name, "namespace": "ihv-cenic"},
            "immutable": True,
            "data": {"plan.json": payload.decode("utf-8")},
        }
        _save(self.output / (name + "-desired.json"), desired)
        current = self.api(["apply", "-f", "-"], desired)
        if current.get("immutable") is not True or current["data"] != desired["data"]:
            raise ValueError("Readback ConfigMap does not match the frozen input")
        _save(self.output / (name + "-native.json"), current)
        return name

    def job(
        self,
        template: dict[str, Any],
        name: str,
        configmap: str | None,
        *,
        index: int = 0,
        inventory: bool = False,
    ) -> dict[str, Any]:
        desired = deepcopy(template)
        desired["metadata"]["name"] = name
        pod = desired["spec"]["template"]["spec"]
        container = pod["containers"][0]
        container["env"] = [{"name": "READBACK_BATCH_INDEX", "value": str(index)}]
        if inventory:
            pod["volumes"] = [v for v in pod["volumes"] if v["name"] != "readback-input"]
            container["volumeMounts"] = [
                m for m in container["volumeMounts"] if m["name"] != "readback-input"
            ]
            container["command"] = [
                *container["command"][:3],
                "inventory",
                "--root",
                "/archive",
            ]
        else:
            if configmap is None:
                raise ValueError("Readback batch requires an immutable plan")
            plan_volume = next(v for v in pod["volumes"] if v["name"] == "readback-input")
            plan_volume["configMap"]["name"] = configmap
        container["command"][3:3] = ["--expected-code-sha256", self.code_sha256]
        _isolation(pod)
        if desired["spec"]["activeDeadlineSeconds"] != 900:
            raise ValueError("Readback must keep its 900-second deadline")
        desired = constrain_job_nodes(
            desired, profiles=["monitoring"], eligible_nodes=self.eligible_nodes
        )
        desired["spec"]["template"]["spec"]["affinity"]["nodeAffinity"][
            "preferredDuringSchedulingIgnoredDuringExecution"
        ] = [
            {
                "weight": 100,
                "preference": {
                    "matchExpressions": [
                        {
                            "key": "topology.kubernetes.io/region",
                            "operator": "In",
                            "values": ["us-east"],
                        }
                    ]
                },
            }
        ]
        _save(self.output / (name + "-desired.json"), desired)
        created = self.api(["create", "-f", "-"], desired)
        end = time.monotonic() + 1000
        while True:
            job = self.api(["get", "job", name])
            _save(self.output / (name + "-native.json"), job)
            conditions = job["status"].get("conditions", [])
            failed = any(
                c["status"] == "True" and c["type"] in ("Failed", "FailureTarget")
                for c in conditions
            )
            if job["status"].get("succeeded") == 1 or failed or time.monotonic() >= end:
                break
            time.sleep(5)
        pods = self.api(["get", "pods", "-l", "job-name=" + name])
        _save(self.output / (name + "-pods.json"), pods)
        log = self.raw(["logs", "job/" + name, "-c", "readback"])
        (self.output / (name + ".log")).write_text(log)
        if (
            job["metadata"]["uid"] != created["metadata"]["uid"]
            or job["status"].get("succeeded") != 1
        ):
            raise ValueError(f"Native readback Job did not complete: {name}")
        if len(pods["items"]) != 1:
            raise ValueError("Readback must have one native Pod")
        native_pod = pods["items"][0]
        _isolation(native_pod["spec"])
        native_container = native_pod["spec"]["containers"][0]
        if native_container["command"] != container["command"] or native_container.get(
            "args"
        ) != container.get("args"):
            raise ValueError("Native readback command differs from the frozen command")
        native_volumes = {v["name"]: v for v in native_pod["spec"]["volumes"]}
        native_plan = native_volumes.get("readback-input", {}).get("configMap", {}).get("name")
        if native_plan != configmap:
            raise ValueError("Native readback input differs from the frozen ConfigMap")
        status = native_pod["status"]["containerStatuses"][0]
        digest = container["image"].split("@")[-1]
        if not status["imageID"].endswith("@" + digest):
            raise ValueError("Native readback image differs from its pinned digest")
        if native_pod["status"]["phase"] != "Succeeded":
            raise ValueError("Native readback Pod did not succeed")
        start = datetime.fromisoformat(job["status"]["startTime"].replace("Z", "+00:00"))
        finish = datetime.fromisoformat(job["status"]["completionTime"].replace("Z", "+00:00"))
        if (finish - start).total_seconds() >= 900:
            raise ValueError("Native readback exceeded the original deadline")
        result = json.loads(log)
        _save(self.output / (name + "-result.json"), result)
        print(
            f"Completed {name} in {(finish - start).total_seconds():.0f} seconds.", flush=True
        )
        return result


def run_readback(
    context: str,
    output: Path,
    *,
    max_bytes: int = 2 * 1024**3,
    parallelism: int = 2,
    eligible_nodes: list[str] | None = None,
) -> dict[str, Any]:
    """Capture, verify and qualify one complete East inventory with native Job evidence.

    Args:
        context: Existing kubectl context with Job and ConfigMap access.
        output: New private directory for immutable inputs and native receipts.
        max_bytes: Maximum ciphertext bytes in each fixed batch.
        parallelism: One or two simultaneous batch Jobs.
        eligible_nodes: Optional normal scheduler pool, subject to registry exclusions.

    Returns:
        Full qualification only after every native batch and final inventory pass.

    Raises:
        ValueError: If data, isolation, deadlines, receipts or source state differ.
        RuntimeError: If Kubernetes access or a native Job fails.
        OSError: If inputs or evidence cannot be read or saved.
    """
    if parallelism not in (1, 2):
        raise ValueError("Readback parallelism must be one or two")
    output.mkdir(parents=True, mode=0o700, exist_ok=False)
    paths = [_TEMPLATE, _CODE, Path(__file__)]
    inputs = {str(p.relative_to(_ROOT)): p.read_bytes() for p in paths}
    source = {name: hashlib.sha256(payload).hexdigest() for name, payload in inputs.items()}
    cluster = _Cluster(
        context, output, eligible_nodes, code_sha256=source[str(_CODE.relative_to(_ROOT))]
    )
    _save(output / "source-hashes.json", source)
    template = yaml.safe_load(inputs[str(_TEMPLATE.relative_to(_ROOT))])
    _isolation(template["spec"]["template"]["spec"])
    claim = cluster.api(["get", "pvc", _CLAIM])
    _save(output / "claim-before.json", claim)
    prefix = "cs-east-rb-" + datetime.now(UTC).strftime("%y%m%d%H%M%S") + "-" + uuid4().hex[:4]
    inventory = cluster.job(template, prefix + "-inventory", None, inventory=True)
    _save(output / "inventory.json", inventory)
    plan = plan_batches(inventory, max_bytes=max_bytes)
    _save(output / "plan.json", plan)
    configmap = cluster.configmap(output / "plan.json")
    receipts = []
    with ThreadPoolExecutor(max_workers=parallelism) as pool:
        batches = iter(plan["batches"])

        def submit_next():
            batch = next(batches, None)
            if batch is None:
                return None
            return pool.submit(
                cluster.job,
                template,
                prefix + f"-b{batch['index']:03}",
                configmap,
                index=batch["index"],
            )

        pending = {future for _ in range(parallelism) if (future := submit_next()) is not None}
        try:
            while pending:
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                # Read every completed result before starting another native Job. A failed
                # future can leave its native Job running until its original deadline.
                completed = [future.result() for future in done]
                receipts.extend(completed)
                pending.update(future for _ in done if (future := submit_next()) is not None)
        except BaseException:
            for future in pending:
                future.cancel()
            raise
    final_inventory = cluster.job(template, prefix + "-final", None, inventory=True)
    _save(output / "final-inventory.json", final_inventory)
    result = qualify_readback(plan, receipts, final_inventory)
    after = cluster.api(["get", "pvc", _CLAIM])
    _save(output / "claim-after.json", after)
    if after["metadata"]["uid"] != claim["metadata"]["uid"] or after["spec"] != claim["spec"]:
        raise ValueError("Archive claim identity or specification changed")
    if source != {
        str(p.relative_to(_ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
    }:
        raise ValueError("Readback source changed during native qualification")
    result.update(
        {
            "at": datetime.now(UTC).isoformat(),
            "native_jobs_qualified": len(receipts) + 2,
            "claim_uid_preserved": True,
            "claim_spec_preserved": True,
            "deadline_seconds_per_job": 900,
            "max_parallel_jobs": parallelism,
            "no_west_credentials_or_api_token": True,
            "read_only_mounts": True,
        }
    )
    _save(output / "qualified.json", result)
    return result


def main() -> int:
    """Run the read-only workflow and print its complete qualification as JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", default="nautilus")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--max-bytes", default=2 * 1024**3, type=int)
    parser.add_argument("--parallelism", default=2, choices=(1, 2), type=int)
    parser.add_argument("--eligible-nodes", help="Optional comma-separated hostname pool")
    args = parser.parse_args()
    try:
        result = run_readback(
            args.context,
            args.output,
            max_bytes=args.max_bytes,
            parallelism=args.parallelism,
            eligible_nodes=args.eligible_nodes.split(",") if args.eligible_nodes else None,
        )
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Readback remains unqualified: {error}\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
