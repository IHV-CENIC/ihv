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


def direct_odm_stage_job_name(dataset_id: str, stage: str) -> str:
    """Return the bounded Job name of one stage of a staged processor.

    Args:
        dataset_id: Stable direct-ODM dataset identifier.
        stage: Processor stage, such as ``sparse`` or ``dense``.

    Returns:
        Deterministic Kubernetes Job name no longer than 63 characters.
    """

    return bounded_kubernetes_job_name(f"map-odm-{stage}", dataset_id)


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


def catalog_job_environment(*extra: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
    """Return the ``envFrom`` and ``env`` of a Job container that reads S3 and the catalog.

    The S3 keys and the runtime role of the live PostGIS catalog come from their secrets, as
    in the Dagster runs.

    Args:
        extra: More environment variables of the container, after the shared ones.

    Returns:
        The ``envFrom`` and ``env`` fields of a container.
    """

    return {
        "envFrom": [
            {"secretRef": {"name": "s3-credentials"}},
            {"secretRef": {"name": "map-dagster-runtime-credentials"}},
        ],
        "env": [
            {"name": "AWS_DEFAULT_REGION", "value": "us-west-2"},
            {"name": "POSTGRES_HOST", "value": "map-postgis"},
            {"name": "PGCONNECT_TIMEOUT", "value": "5"},
            *extra,
        ],
    }


def place_direct_odm_job(job: dict[str, Any]) -> dict[str, Any]:
    """Keep a stage Job off the ``dagster-runs`` exclusion profile, and set its region rule.

    The ``dagster-runs`` exclusion profile names the nodes that Dagster runs must avoid. The
    splat Jobs use it too. ``set_direct_odm_region`` then chooses the us-west rule from the
    workspace volume. Call this function once for each new Job manifest.

    Args:
        job: Rendered stage Job manifest.

    Returns:
        A copy of the Job that avoids the ``dagster-runs`` exclusion profile and requires or
        prefers us-west.
    """

    return set_direct_odm_region(constrain_job_nodes(job, profiles=["dagster-runs"]))


def _us_west() -> dict[str, Any]:
    """Return a new node selector expression for the us-west region."""

    return {"key": "topology.kubernetes.io/region", "operator": "In", "values": ["us-west"]}


def set_direct_odm_region(job: dict[str, Any]) -> dict[str, Any]:
    """Require us-west for a Job whose workspace is the scratch claim, else prefer it.

    A workspace stage reads and writes the West CephFS scratch claim in bulk. On December 8,
    2026 one reader in us-west read that claim four times faster than one reader in us-east,
    so that stage must run in us-west. A stage on a node-local disk or on S3 writes little to
    the claim, so it prefers us-west and can run in another region when West has no room.
    The function replaces an earlier us-west rule, so a builder that changes the volumes of a
    placed Job calls it again.

    Args:
        job: Stage Job manifest with a required node rule, changed in place.

    Returns:
        The same Job with exactly one us-west rule.
    """

    pod = job["spec"]["template"]["spec"]
    node_affinity = pod["affinity"]["nodeAffinity"]
    required = node_affinity["requiredDuringSchedulingIgnoredDuringExecution"]
    terms = required["nodeSelectorTerms"]
    for term in terms:
        term["matchExpressions"] = [
            expression for expression in term["matchExpressions"] if expression != _us_west()
        ]
    preferred = [
        rule
        for rule in node_affinity.pop("preferredDuringSchedulingIgnoredDuringExecution", [])
        if rule["preference"] != {"matchExpressions": [_us_west()]}
    ]
    scratch_workspace = {
        "name": "workspace",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    }
    if scratch_workspace in pod.get("volumes", []):
        for term in terms:
            term["matchExpressions"].append(_us_west())
    else:
        preferred.append({"weight": 100, "preference": {"matchExpressions": [_us_west()]}})
    if preferred:
        node_affinity["preferredDuringSchedulingIgnoredDuringExecution"] = preferred
    return job


__all__ = [
    "DIRECT_ODM_JOB_NAMESPACE",
    "DIRECT_ODM_SCRATCH_CLAIM",
    "catalog_job_environment",
    "direct_odm_job_name",
    "direct_odm_retry_job_name",
    "direct_odm_stage_job_name",
    "direct_odm_scratch_workspace_volume",
    "place_direct_odm_job",
    "set_direct_odm_region",
]
