"""Journal and monitor one sensor migration before the deployment changes API Pods."""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import os
import re
from pathlib import Path
import time
from typing import Any
from uuid import uuid4

import yaml

from common.io import kubectl as kubectl_cli
from k8s.migrations.sensor_migration_abort import MigrationRun, monitor_migration_run


def kubectl(namespace: str, *args: str) -> Any:
    """Run a bounded tenant operation, returning JSON when output exists.

    Args:
        namespace: Tenant namespace of the operation.
        *args: kubectl arguments, for example ``"get", "pod", name, "-o", "json"``.

    Returns:
        The decoded reply, or ``None`` when kubectl writes no output.

    Raises:
        common.io.kubectl.KubectlError: If kubectl exits with an error.
        subprocess.TimeoutExpired: If kubectl runs longer than 30 seconds.
    """
    return kubectl_cli.run_json(*args, namespace=namespace, request_timeout=15, timeout=30)


def record(directory: Path, name: str, value: Any) -> None:
    """Preserve a phase record without overwriting earlier evidence."""
    with (directory / (name + ".json")).open("x") as stream:
        json.dump(value, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())


def read(directory: Path, name: str) -> Any:
    """Read an immutable phase record."""
    return json.loads((directory / (name + ".json")).read_text())


def execute_probe(
    namespace: str, pod: dict[str, Any], action: str, identity: str, url: str | None = None
) -> dict[str, Any]:
    """Execute the runtime probe only in the recorded controller Pod."""
    name = pod["metadata"]["name"]
    live = kubectl(namespace, "get", "pod", name, "-o", "json")
    if live["metadata"]["uid"] != pod["metadata"]["uid"] or live["metadata"].get(
        "deletionTimestamp"
    ):
        raise RuntimeError("Migration controller Pod identity changed")
    for field in (
        "containers",
        "volumes",
        "automountServiceAccountToken",
        "serviceAccountName",
    ):
        if live["spec"].get(field) != pod["spec"].get(field):
            raise RuntimeError("Migration controller Pod configuration changed")
    args = [
        "exec",
        name,
        "-c",
        "migrate",
        "--",
        "python",
        "-m",
        "ingestion.sensors.migration_probe",
        action,
        identity,
    ]
    if url is not None:
        args.extend(["--url", url])
    return kubectl(namespace, *args)


def require_bootstrap_absent(namespace: str, api_name: str) -> None:
    """Reject bootstrap if either API resource exists at the time of the check."""
    for resource in ("deployment", "service"):
        if (
            kubectl(namespace, "get", resource, api_name, "--ignore-not-found", "-o", "json")
            is not None
        ):
            raise RuntimeError("Bootstrap requires an absent sensor API")


def verify_write(
    namespace: str, controller: dict[str, Any], directory: Path, url: str | None
) -> None:
    """Journal each synthetic event before verifying its committed database row."""
    identity = str(uuid4())
    record(
        directory, "event-" + identity, {"event_id": identity, "event_type": "migration_probe"}
    )
    result = execute_probe(namespace, controller, "write", identity, url)
    if result.get("committed") != identity:
        raise RuntimeError("Migration probe result did not verify the requested event")


def remove_controller(namespace: str, controller: dict[str, Any], directory: Path) -> None:
    """Delete the recorded controller with a UID precondition and verify absence."""
    options = {
        "apiVersion": "v1",
        "kind": "DeleteOptions",
        "preconditions": {"uid": controller["metadata"]["uid"]},
    }
    if not (directory / "controller-delete.json").exists():
        record(directory, "controller-delete", options)
    deadline = time.monotonic() + 90
    while True:
        live = kubectl(
            namespace,
            "get",
            "pod",
            controller["metadata"]["name"],
            "--ignore-not-found",
            "-o",
            "json",
        )
        if live is None:
            return
        if live["metadata"]["uid"] != controller["metadata"]["uid"]:
            raise RuntimeError("Migration controller Pod identity changed during cleanup")
        if not live["metadata"].get("deletionTimestamp"):
            kubectl(
                namespace,
                "delete",
                "--raw",
                "/api/v1/namespaces/" + namespace + "/pods/" + controller["metadata"]["name"],
                "-f",
                str(directory / "controller-delete.json"),
            )
        if time.monotonic() >= deadline:
            raise TimeoutError("Observe the existing migration controller deletion")
        time.sleep(1)


def deploy(
    manifest_path: Path,
    directory: Path,
    namespace: str,
    *,
    bootstrap: bool = False,
    api_name: str = "map-sensor-ingestion",
) -> None:
    """Run or resume one journaled migration and retain failed runs for inspection.

    Existing installations require an API write before migration starts. Bootstrap is explicit
    and requires both the API Deployment and Service to be absent. It verifies a direct write
    after migration, before the caller creates the API. A journal never starts another Job.

    Args:
        manifest_path: Rendered migration Job with the candidate runtime image.
        directory: Durable directory unique to this migration, reused for observation retries.
        namespace: Tenant namespace for all operations.
        bootstrap: Permit a first installation with no existing API.
        api_name: Sensor Deployment and Service name, also used for isolated rehearsals.

    Raises:
        Exception: A preflight, resource identity, write probe, or migration fails.
        TimeoutError: Observe the same resources when the time window expires.
    """
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", api_name):
        raise ValueError("Sensor API name must be a DNS label")
    api_url = "http://" + api_name + ":8080"
    raw = manifest_path.read_bytes()
    request = {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "namespace": namespace,
        "bootstrap": bootstrap,
        "api_name": api_name,
    }
    manifest = yaml.safe_load(raw)
    spec = manifest["spec"]["template"]["spec"]
    container = spec["containers"][0]
    if (
        manifest.get("kind") != "Job"
        or manifest["metadata"].get("namespace", namespace) != namespace
        or manifest["spec"].get("backoffLimit") != 0
        or len(spec["containers"]) != 1
        or container.get("command") != ["python", "-m", "ingestion.sensors.migrate"]
        or spec.get("restartPolicy") != "Never"
        or spec.get("automountServiceAccountToken") is not False
        or manifest["spec"].get("parallelism", 1) != 1
        or manifest["spec"].get("completions", 1) != 1
        or not re.fullmatch(r".+@sha256:[0-9a-f]{64}", container["image"])
        or not any(
            e.get("name") == "SENSOR_INGESTION_MIGRATION_POD_UID"
            and e.get("valueFrom", {}).get("fieldRef", {}).get("fieldPath") == "metadata.uid"
            for e in container.get("env", [])
        )
    ):
        raise ValueError("Migration manifest contract is invalid")
    if directory.exists():
        if read(directory, "request") != request:
            raise RuntimeError("Migration journal belongs to a different request")
        if (directory / "complete.json").exists():
            return
    else:
        directory.mkdir(parents=True, mode=0o700)
        record(directory, "request", request)
    if not (directory / "controller.json").exists():
        if (directory / "controller-request.json").exists():
            raise RuntimeError(
                "Controller creation response is uncertain; inspect its recorded request"
            )
        deployment = kubectl(
            namespace,
            "get",
            "deployment",
            api_name,
            "--ignore-not-found",
            "-o",
            "json",
        )
        if bootstrap:
            require_bootstrap_absent(namespace, api_name)
        elif deployment is None:
            raise RuntimeError(
                "Sensor API is absent; use explicit bootstrap for a first installation"
            )
        controller_spec = deepcopy(spec)
        controller_spec["activeDeadlineSeconds"] = 1800
        controller_spec["containers"][0]["command"] = [
            "python",
            "-c",
            "import time; time.sleep(1800)",
        ]
        controller_manifest = {
            "apiVersion": "v1",
            "kind": "Pod",
            "metadata": {
                "name": "sensor-migration-controller-" + uuid4().hex[:12],
                "namespace": namespace,
            },
            "spec": controller_spec,
        }
        record(directory, "controller-request", controller_manifest)
        controller = kubectl(
            namespace, "create", "-f", str(directory / "controller-request.json"), "-o", "json"
        )
        record(directory, "controller", controller)
    else:
        controller = read(directory, "controller")
    if not (directory / "job.json").exists():
        if (directory / "job-request.json").exists():
            raise RuntimeError(
                "Migration creation response is uncertain; inspect its recorded request"
            )
        deadline = time.monotonic() + 180
        while True:
            live = kubectl(
                namespace, "get", "pod", controller["metadata"]["name"], "-o", "json"
            )
            if live["metadata"]["uid"] != controller["metadata"]["uid"]:
                raise RuntimeError("Migration controller Pod identity changed")
            if live.get("status", {}).get("phase") == "Running":
                break
            if time.monotonic() >= deadline:
                raise TimeoutError("Observe the existing migration controller Pod")
            time.sleep(1)
        if bootstrap:
            require_bootstrap_absent(namespace, api_name)
        else:
            verify_write(namespace, controller, directory, api_url)
        record(directory, "job-request", manifest)
        job = kubectl(
            namespace, "create", "-f", str(directory / "job-request.json"), "-o", "json"
        )
        record(directory, "job", job)
    else:
        job = read(directory, "job")
    if not (directory / "run.json").exists():
        deadline = time.monotonic() + 180
        while True:
            pods = kubectl(namespace, "get", "pods", "-o", "json")["items"]
            owned = [
                pod
                for pod in pods
                if any(
                    owner.get("controller") and owner.get("uid") == job["metadata"]["uid"]
                    for owner in pod["metadata"].get("ownerReferences", [])
                )
            ]
            if len(owned) > 1:
                raise RuntimeError("Migration Job has multiple Pods")
            if owned:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError("Observe the existing migration Job")
            time.sleep(1)
        run = MigrationRun(
            namespace,
            job["metadata"]["name"],
            job["metadata"]["uid"],
            owned[0]["metadata"]["name"],
            owned[0]["metadata"]["uid"],
            container["image"],
        )
        record(directory, "run", run.__dict__)
    else:
        run = MigrationRun(**read(directory, "run"))

    def write() -> None:
        verify_write(namespace, controller, directory, api_url)

    def terminate(uid: str) -> tuple[int, ...]:
        return tuple(execute_probe(namespace, controller, "terminate", uid)["terminated"])

    if not (directory / "verified.json").exists():
        if bootstrap:
            require_bootstrap_absent(namespace, api_name)
            # No API exists yet, so there are no live ingestion writes to protect.
            monitor_migration_run(
                run,
                terminate_sessions=terminate,
                verify_write=lambda: require_bootstrap_absent(namespace, api_name),
            )
            verify_write(namespace, controller, directory, None)
        else:
            monitor_migration_run(run, terminate_sessions=terminate, verify_write=write)
        record(directory, "verified", {"job_uid": run.job_uid, "writes_verified": True})
    remove_controller(namespace, controller, directory)
    record(directory, "complete", {"job_uid": run.job_uid, "writes_verified": True})


def main() -> None:
    """Read one deployment request and retain its journal across retries."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--namespace", default="ihv-cenic")
    parser.add_argument("--bootstrap", action="store_true")
    parser.add_argument("--api-name", default="map-sensor-ingestion")
    args = parser.parse_args()
    deploy(
        args.manifest,
        args.journal,
        args.namespace,
        bootstrap=args.bootstrap,
        api_name=args.api_name,
    )


if __name__ == "__main__":
    main()
