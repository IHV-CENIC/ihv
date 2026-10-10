"""Preserve established source TLS and refuse unsafe CVAT database deployment states."""

import argparse
import json
import subprocess
from typing import Any


def deployment_mode(
    source: dict[str, Any],
    certificate: dict[str, Any],
    claim: dict[str, Any],
    service: dict[str, Any],
) -> str:
    """Select bootstrap or regional values without downgrading or reviving a source.

    Args:
        source: Native source StatefulSet, or an empty mapping when absent.
        certificate: Source TLS Certificate, or an empty mapping when absent.
        claim: Native source data PVC, or an empty mapping when absent.
        service: Native writer Service, or an empty mapping when absent.

    Returns:
        ``bootstrap`` for a fresh install or an intact legacy source without regional TLS.
        ``regional`` for a ready source with its current TLS certificate and reloader.

    Raises:
        RuntimeError: Any input is deleting, or TLS, storage, or writer routing is unsafe.
    """
    for label, resource in (
        ("source StatefulSet", source),
        ("TLS Certificate", certificate),
        ("data claim", claim),
        ("writer Service", service),
    ):
        if resource.get("metadata", {}).get("deletionTimestamp"):
            raise RuntimeError(f"The CVAT {label} is deleting. Reconcile before deployment.")

    containers = (
        source.get("spec", {}).get("template", {}).get("spec", {}).get("containers", [])
    )
    reloaders = [c for c in containers if c.get("name") == "tls-reload"]
    if source and source.get("spec", {}).get("replicas") != 1:
        raise RuntimeError(
            "The CVAT source is not the active single writer. Reconcile before deployment."
        )
    if not source and (claim or service):
        raise RuntimeError(
            "Retained CVAT resources have no native source. Reconcile writer ownership first."
        )
    if source:
        if claim.get("status", {}).get("phase") != "Bound":
            raise RuntimeError("The existing CVAT data claim is not bound.")
        if (
            service.get("spec", {}).get("selector")
            != source["spec"]["selector"]["matchLabels"]
        ):
            raise RuntimeError(
                "CVAT routes to another writer. Do not redeploy the native source."
            )
    regional_volume = any(
        volume.get("name") == "regional-tls"
        for volume in source.get("spec", {})
        .get("template", {})
        .get("spec", {})
        .get("volumes", [])
    )
    if not reloaders and not certificate and not regional_volume:
        return "bootstrap"
    if len(reloaders) != 1 or not certificate:
        raise RuntimeError(
            "CVAT source TLS is incomplete. Finish or reconcile the guarded rollout."
        )
    if "--tls-only" not in reloaders[0].get("args", []):
        raise RuntimeError(
            "The CVAT source reloader differs from the maintained configuration."
        )
    if source.get("status", {}).get("readyReplicas") != 1:
        raise RuntimeError("The CVAT source must be ready before an ordinary upgrade.")
    generation = certificate.get("metadata", {}).get("generation")
    conditions = certificate.get("status", {}).get("conditions", [])
    if not any(
        c.get("type") == "Ready"
        and c.get("status") == "True"
        and c.get("observedGeneration") == generation
        for c in conditions
    ):
        raise RuntimeError(
            "The CVAT source certificate is not ready for its current specification."
        )
    return "regional"


def main() -> None:
    """Read tenant-owned resource state and print the selected values mode."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--release", required=True)
    args = parser.parse_args()

    def get(kind: str, name: str) -> dict[str, Any]:
        result = subprocess.run(
            [
                "kubectl",
                "--request-timeout=15s",
                "-n",
                args.namespace,
                "get",
                kind,
                name,
                "--ignore-not-found",
                "-o",
                "json",
            ],
            capture_output=True,
            text=True,
            timeout=25,
            check=True,
        )
        return json.loads(result.stdout) if result.stdout.strip() else {}

    name = args.release + "-postgresql"
    mode = deployment_mode(
        get("statefulset", name),
        get("certificate", args.release + "-postgres-source-server"),
        get("pvc", "data-" + name + "-0"),
        get("service", name),
    )
    if mode == "regional" and (args.release != "cvat" or args.namespace != "ihv-cenic"):
        raise RuntimeError("The regional overlay is scoped to ihv-cenic/cvat.")
    print(mode)


if __name__ == "__main__":
    main()
