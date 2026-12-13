"""Own the identity, workspace, and node placement contracts of direct-ODM Kubernetes Jobs.

Stage renderers consume this module directly so they do not duplicate the namespace,
scratch-PVC, or node placement contract. Processor and retry names remain here.
Transfer names belong to their stage-parameterized renderer.
"""

from __future__ import annotations

from typing import Any

from ingestion.kubernetes.kubernetes_job_identity import bounded_kubernetes_job_name
from k8s.nodes.cluster_node_exclusions import constrain_job_nodes

DIRECT_ODM_JOB_NAMESPACE = "ihv-cenic"
DIRECT_ODM_SCRATCH_CLAIM = "map-direct-odm-scratch-west-v1"


def direct_odm_job_name(dataset_id: str) -> str:
    """Return the bounded processor Job name for a dataset.

    Args:
        dataset_id: Stable direct-ODM dataset identifier.

    Returns:
        Deterministic Kubernetes Job name no longer than 63 characters.
    """

    return bounded_kubernetes_job_name("map-odm", dataset_id)


def direct_odm_retry_job_name(dataset_id: str, retry_token: str) -> str:
    """Return the bounded processor Job name for one targeted retry.

    Args:
        dataset_id: Stable direct-ODM dataset identifier.
        retry_token: Operator-selected token that distinguishes the replacement Job.

    Returns:
        Deterministic retry Job name no longer than 63 characters.
    """

    return bounded_kubernetes_job_name("map-odm-retry", f"{dataset_id}-{retry_token}")


def direct_odm_scratch_workspace_volume() -> dict[str, Any]:
    """Return the shared CephFS workspace volume definition.

    Returns:
        Kubernetes persistent-volume claim entry used by every direct-ODM workspace stage.
    """

    return {
        "name": "workspace",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    }


def place_direct_odm_job(job: dict[str, Any]) -> dict[str, Any]:
    """Keep a stage Job off the ``dagster-runs`` exclusion profile, and prefer us-west.

    The ``dagster-runs`` exclusion profile names the nodes that Dagster runs must avoid. The
    splat Jobs use it too. The workspace stages read and write the West CephFS scratch claim.
    On December 8, 2026 one reader in us-west read that claim four times faster than one
    reader in us-east. Call this function once for each new Job manifest.

    Args:
        job: Rendered stage Job manifest.

    Returns:
        A copy of the Job that avoids the ``dagster-runs`` exclusion profile and prefers
        us-west.
    """

    placed = constrain_job_nodes(job, profiles=["dagster-runs"])
    pod = placed["spec"]["template"]["spec"]
    node_affinity = pod.setdefault("affinity", {}).setdefault("nodeAffinity", {})
    node_affinity.setdefault("preferredDuringSchedulingIgnoredDuringExecution", []).append(
        {
            "weight": 100,
            "preference": {
                "matchExpressions": [
                    {
                        "key": "topology.kubernetes.io/region",
                        "operator": "In",
                        "values": ["us-west"],
                    }
                ]
            },
        }
    )
    return placed


__all__ = [
    "DIRECT_ODM_JOB_NAMESPACE",
    "DIRECT_ODM_SCRATCH_CLAIM",
    "direct_odm_job_name",
    "direct_odm_retry_job_name",
    "direct_odm_scratch_workspace_volume",
    "place_direct_odm_job",
]
