"""Keep native review builds bounded across CI cancellation and timeout."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Any


def _command(namespace: str, *arguments: str, timeout: float = 20) -> str:
    result = subprocess.run(
        ["kubectl", "--request-timeout=15s", "-n", namespace, *arguments],
        check=True,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return result.stdout


def _kubectl(namespace: str, *arguments: str, timeout: float = 20) -> dict[str, Any] | None:
    output = _command(namespace, *arguments, timeout=timeout)
    if not output.strip():
        return None
    payload = json.loads(output)
    if not isinstance(payload, dict):
        raise ValueError("Kubernetes response must be an object")
    return payload


def _capture_logs(namespace: str, name: str, target: Path) -> None:
    try:
        output = _command(
            namespace, "logs", f"job/{name}", "--all-containers=true", "--tail=200"
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        output = f"Native logs unavailable: {type(error).__name__}\n"
    output = re.sub(r"(https?://)[^/@\s]+:[^/@\s]+@", r"\1[REDACTED]@", output)
    output = re.sub(r"(?:glpat-|glrt-|glcbt-)[A-Za-z0-9_-]+", "[REDACTED]", output)
    target.write_text(output)


def _terminal(job: dict[str, Any]) -> bool:
    return any(
        row.get("type") in {"Complete", "Failed"} and row.get("status") == "True"
        for row in job.get("status", {}).get("conditions", [])
    )


def _items(payload: dict[str, Any] | None, kind: str) -> list[dict[str, Any]]:
    if payload is None or not isinstance(payload.get("items"), list):
        raise ValueError(f"Native build {kind} inventory is missing")
    return payload["items"]


def _active_pods(pods: dict[str, Any] | None, uid: str) -> list[str]:
    if pods is None or not isinstance(pods.get("items"), list):
        raise ValueError("Native build Pod inventory is missing")
    return [
        row["metadata"]["name"]
        for row in pods["items"]
        if any(owner.get("uid") == uid for owner in row["metadata"].get("ownerReferences", []))
        and row.get("status", {}).get("phase") not in {"Failed", "Succeeded"}
    ]


@dataclass(frozen=True)
class NativeBuild:
    """Bind one native build to one project, CI job, and namespace."""

    project_id: str
    ci_job_id: str
    namespace: str

    @classmethod
    def from_environment(cls) -> NativeBuild | None:
        project = os.environ.get("CI_PROJECT_ID", "")
        job = os.environ.get("CI_JOB_ID", "")
        if not project and not job:
            return None
        if not all(re.fullmatch(r"[1-9][0-9]*", value) for value in (project, job)):
            raise ValueError("CI project and job IDs must be positive integers")
        build = cls(project, job, os.environ.get("K8S_NAMESPACE", "ihv-cenic"))
        if len(build.namespace) > 63 or not re.fullmatch(
            r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", build.namespace
        ):
            raise ValueError("CI build namespace must be a DNS label")
        if len(build.name) > 63:
            raise ValueError("CI build Job name exceeds 63 characters")
        return build

    @property
    def prefix(self) -> str:
        return f"ihv-review-{self.project_id}-"

    @property
    def name(self) -> str:
        return f"{self.prefix}{self.ci_job_id}"

    def identity(self) -> dict[str, str]:
        return {**asdict(self), "name": self.name}

    def require_idle(self) -> None:
        """Refuse another native build while an earlier CI build is unfinished.

        A build is unfinished while its Job is not terminal or one of its Pods is live. The
        API server filters both reads. The Job read leaves out succeeded Jobs, and the Pod
        read returns only live Pods. A succeeded Job with a live Pod still blocks, through
        the Pod read. A succeeded Job with no live Pod counts as finished, even before its
        ``Complete`` condition appears, because a build Job runs one completion.
        """
        jobs = _items(
            _kubectl(
                self.namespace,
                "get",
                "jobs",
                "--field-selector=status.successful!=1",
                "-o",
                "json",
                timeout=60,
            ),
            "Job",
        )
        pods = _items(
            _kubectl(
                self.namespace,
                "get",
                "pods",
                "--field-selector=status.phase!=Succeeded,status.phase!=Failed",
                "-o",
                "json",
                timeout=60,
            ),
            "Pod",
        )
        active = {
            row["metadata"]["name"]
            for row in jobs
            if row["metadata"]["name"].startswith(self.prefix) and not _terminal(row)
        } | {
            owner["name"]
            for row in pods
            for owner in row["metadata"].get("ownerReferences", [])
            if owner.get("kind") == "Job" and str(owner.get("name")).startswith(self.prefix)
        }
        if active:
            raise RuntimeError(
                f"Earlier native builds require reconciliation: {sorted(active)}"
            )


def reconcile(report: Path, *, timeout: float = 60) -> None:
    """End an unfinished owned build by deadline, retaining its Job and receipt."""
    if not report.exists():
        return
    receipt = json.loads(report.read_text())
    identity = receipt.get("native_job")
    if identity is None:
        return
    build = NativeBuild.from_environment()
    if build is None or identity != build.identity():
        raise ValueError("Build receipt does not match this CI job identity")
    job = _kubectl(
        build.namespace, "get", "job", build.name, "--ignore-not-found", "-o", "json"
    )
    if job is None:
        receipt["native_job_state"] = "absent"
        report.write_text(json.dumps(receipt, indent=2) + "\n")
        return
    uid = job["metadata"]["uid"]
    if receipt.get("native_job_uid", uid) != uid:
        raise RuntimeError("Native build Job UID differs from the saved receipt")
    receipt["native_job_uid"] = uid
    receipt["native_job_status"] = job.get("status", {})
    report.write_text(json.dumps(receipt, indent=2) + "\n")
    if not _terminal(job):
        logs = report.with_suffix(".native.log")
        _capture_logs(build.namespace, build.name, logs)
        receipt["native_log"] = logs.name
        report.write_text(json.dumps(receipt, indent=2) + "\n")
        _kubectl(
            build.namespace,
            "patch",
            "job",
            build.name,
            "--type=json",
            "-p",
            json.dumps(
                [
                    {"op": "test", "path": "/metadata/uid", "value": uid},
                    {"op": "add", "path": "/spec/activeDeadlineSeconds", "value": 1},
                ]
            ),
            "-o",
            "json",
        )
    deadline = time.monotonic() + timeout
    while True:
        job = _kubectl(build.namespace, "get", "job", build.name, "-o", "json")
        if job is None or job["metadata"]["uid"] != uid:
            raise RuntimeError("Native build Job identity changed during reconciliation")
        pods = _kubectl(
            build.namespace, "get", "pods", "-l", f"job-name={build.name}", "-o", "json"
        )
        active = _active_pods(pods, uid)
        receipt["native_job_status"] = job.get("status", {})
        receipt["native_active_pods"] = active
        settled = _terminal(job) and not active
        receipt["native_job_state"] = "terminal" if settled else "unsettled"
        report.write_text(json.dumps(receipt, indent=2) + "\n")
        if settled:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError("Native build is not terminal; later builds remain blocked")
        time.sleep(2)
