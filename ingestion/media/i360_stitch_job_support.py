"""Own invariants shared by I360 transfer and Media SDK Job renderers."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from typing import Any

from ingestion.kubernetes.kubernetes_job_identity import bounded_kubernetes_job_name
from ingestion.odm.direct.batch_job_support import DIRECT_ODM_SCRATCH_CLAIM
from common.values.text_values import identifier_slug as _identifier_slug

I360_STITCH_JOB_NAMESPACE = "ihv-cenic"
# The stages share the West scratch claim of the direct-ODM Jobs. The older
# ``map-direct-odm-scratch`` claim is in the Pacific Ceph pool, outside West.
I360_STITCH_SCRATCH_CLAIM = DIRECT_ODM_SCRATCH_CLAIM


def validate_i360_stitch_entry(entry: Mapping[str, Any]) -> list[str]:
    """Validate a derivative row and return its selected source paths.

    Args:
        entry: Planned derivative row to render as I360 stage Jobs.

    Returns:
        Sorted, unique INSV paths relative to the row's source prefix.

    Raises:
        ValueError: If the row is not a complete Media SDK panorama plan.
    """

    if str(entry.get("source_asset_class") or "") != "i360_row_video":
        raise ValueError("expected i360_row_video derivative job")
    if str(entry.get("product_name") or "") != "panorama":
        raise ValueError("expected I360 panorama derivative job")
    if str(entry.get("required_tool") or "") != "i360_media_sdk":
        raise ValueError("expected i360_media_sdk derivative job")
    for key in ("set_id", "source_prefix", "destination_prefix"):
        if not str(entry.get(key) or "").strip():
            raise ValueError(f"I360 stitch job is missing {key}")
    return _i360_source_files(entry)


def _i360_source_files(entry: Mapping[str, Any]) -> list[str]:
    """Return validated INSV paths relative to an I360 source prefix.

    Args:
        entry: Planned derivative row with an optional ``source_files`` list.

    Returns:
        Sorted, unique relative paths, or an empty list for a prefix-wide transfer.

    Raises:
        ValueError: If ``source_files`` is not a list of safe relative INSV paths.
    """

    configured = entry.get("source_files")
    if configured is None:
        return []
    if isinstance(configured, str) or not isinstance(configured, Sequence):
        raise ValueError("I360 source_files must be a list of relative .insv paths")

    source_files: list[str] = []
    for value in configured:
        path = str(value).replace("\\", "/").strip().strip("/")
        if (
            not path
            or path.startswith("../")
            or "/../" in path
            or not path.lower().endswith(".insv")
        ):
            raise ValueError("I360 source_files must contain safe relative .insv paths")
        source_files.append(path)
    return sorted(set(source_files))


def i360_scratch_workspace_volume(scratch_claim: str) -> dict[str, Any]:
    """Return the validated shared-workspace PVC volume definition.

    Args:
        scratch_claim: Existing ReadWriteMany PVC shared by all three stages.

    Returns:
        Kubernetes Pod volume using the selected claim.

    Raises:
        ValueError: If the claim is not a valid Kubernetes resource name.
    """

    claim_name = str(scratch_claim).strip()
    if not re.fullmatch(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?", claim_name):
        raise ValueError("I360 scratch_claim must be a valid Kubernetes PVC name")

    return {
        "name": "workspace",
        "persistentVolumeClaim": {"claimName": claim_name},
    }


def i360_transfer_node_selector(transfer_node: str | None) -> dict[str, str] | None:
    """Return an optional Linux host pin for the two transfer Jobs.

    Args:
        transfer_node: Kubernetes hostname selected for CephFS transfer work.

    Returns:
        A Linux node selector when a hostname is supplied, otherwise ``None``.
    """

    if not transfer_node:
        return None
    return {"kubernetes.io/hostname": transfer_node, "kubernetes.io/os": "linux"}


def i360_stage_job_name(
    prefix: str,
    dataset_id: str,
    *,
    batch_id: str | None = None,
) -> str:
    """Build a bounded stage name that remains distinct after slug truncation.

    Args:
        prefix: Stable Kubernetes Job prefix for the stage.
        dataset_id: Derivative dataset identifier.
        batch_id: Optional execution identity used to isolate retries.

    Returns:
        DNS-compatible Kubernetes Job name no longer than 63 characters.
    """

    run_id = f"{batch_id}:{dataset_id}" if batch_id else dataset_id
    return bounded_kubernetes_job_name(prefix, dataset_id, hash_value=run_id)


def i360_workspace_id(dataset_id: str, batch_id: str) -> str:
    """Return a batch-isolated shared workspace name for one derivative.

    Args:
        dataset_id: Derivative dataset identifier.
        batch_id: Execution identity shared by all three stages.

    Returns:
        Stable workspace directory name for the dataset and batch.
    """

    digest = hashlib.sha1(f"{batch_id}:{dataset_id}".encode()).hexdigest()[:8]
    return f"i360-{_identifier_slug(dataset_id)[:48]}-{digest}".rstrip("-")


__all__ = [
    "I360_STITCH_JOB_NAMESPACE",
    "I360_STITCH_SCRATCH_CLAIM",
    "i360_scratch_workspace_volume",
    "i360_stage_job_name",
    "i360_transfer_node_selector",
    "i360_workspace_id",
    "validate_i360_stitch_entry",
]
