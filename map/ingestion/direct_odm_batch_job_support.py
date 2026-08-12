"""Own shared identity and workspace contracts for direct-ODM Kubernetes Jobs.

The processor and transfer renderers consume this module directly so stage-specific owners do
not duplicate namespace, scratch-PVC, or bounded Job-name policy.
"""

from __future__ import annotations

from typing import Any

from map.ingestion.kubernetes_job_identity import bounded_kubernetes_job_name

DIRECT_ODM_JOB_NAMESPACE = "ihv-cenic"
DIRECT_ODM_SCRATCH_CLAIM = "map-direct-odm-scratch"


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


def direct_odm_download_job_name(dataset_id: str) -> str:
    """Return the bounded source-download Job name for a dataset.

    Args:
        dataset_id: Stable direct-ODM dataset identifier.

    Returns:
        Deterministic Kubernetes Job name no longer than 63 characters.
    """

    return bounded_kubernetes_job_name("map-download", dataset_id)


def direct_odm_workspace_upload_job_name(dataset_id: str) -> str:
    """Return the bounded workspace-publication Job name for a dataset.

    Args:
        dataset_id: Stable direct-ODM dataset identifier.

    Returns:
        Deterministic Kubernetes Job name no longer than 63 characters.
    """

    return bounded_kubernetes_job_name("map-upload", dataset_id)


def direct_odm_scratch_workspace_volume() -> dict[str, Any]:
    """Return the shared CephFS workspace volume definition.

    Returns:
        Kubernetes persistent-volume claim entry used by every direct-ODM workspace stage.
    """

    return {
        "name": "workspace",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    }


__all__ = [
    "DIRECT_ODM_JOB_NAMESPACE",
    "DIRECT_ODM_SCRATCH_CLAIM",
    "direct_odm_download_job_name",
    "direct_odm_job_name",
    "direct_odm_retry_job_name",
    "direct_odm_scratch_workspace_volume",
    "direct_odm_workspace_upload_job_name",
]
