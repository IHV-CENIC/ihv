"""Advance direct-ODM publication retries, COG verification, and registration.

The per-entry batch state machine calls this module after high-resource ODM processing. It owns
only low-resource workspace/COG publication transitions and public COG evidence; manifest and
batch-tick persistence remain with ``direct_odm_batch_runner``.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from map.ingestion.catalog_backends import catalog_store_from_settings as _catalog_store
from map.ingestion.direct_odm_batch_jobs import (
    build_direct_odm_workspace_upload_job as _build_workspace_upload_job,
)
from map.ingestion.direct_odm_batch_jobs import build_fullres_cog_job as _build_cog_job
from map.ingestion.direct_odm_batch_kubernetes import create_job as _create_job
from map.ingestion.direct_odm_batch_kubernetes import delete_job as _delete_job
from map.ingestion.direct_odm_batch_kubernetes import job_state as _job_state
from map.ingestion.sorted_odm_publication import (
    public_asset_is_available as _public_asset_is_available,
)
from map.ingestion.sorted_odm_publication import (
    public_cog_spatial_metadata as _public_cog_spatial_metadata,
)
from map.ingestion.sorted_odm_registration import (
    register_published_sorted_odm_products as _register_products,
)


PUBLICATION_AUTO_RETRY_LIMIT = 2


def queue_publication_retry(
    entry: Mapping[str, Any],
    execution: dict[str, Any],
    *,
    stage: str,
    failure_reason: str,
    job_name: str,
    job_namespace: str,
    batch_api: Any,
) -> dict[str, str]:
    """Delete one failed publication Job and queue its bounded replacement.

    Args:
        entry: Approval-manifest candidate with a durable dataset ID.
        execution: Mutable execution section for that candidate.
        stage: Publication stage, either ``workspace_upload`` or ``cog``.
        failure_reason: Stable reason recorded in manifest retry history.
        job_name: Failed or missing deterministic Job name.
        job_namespace: Namespace of that Job.
        batch_api: Kubernetes BatchV1 API-compatible client.

    Returns:
        Dataset ID and the queued or terminal execution state.
    """

    attempts = execution.setdefault("publication_retry_attempts", {})
    previous_attempts = int(attempts.get(stage) or 0)
    dataset_id = str(entry["dataset_id"])
    if previous_attempts >= PUBLICATION_AUTO_RETRY_LIMIT:
        execution["state"] = "failed"
        execution["reason"] = f"{failure_reason}_auto_retry_exhausted"
        return {"dataset_id": dataset_id, "state": "failed"}
    attempts[stage] = previous_attempts + 1
    execution.setdefault("retry_history", []).append(
        {
            "attempt": previous_attempts + 1,
            "automatic": True,
            "job_name": job_name,
            "job_namespace": job_namespace,
            "reason": failure_reason,
            "stage": stage,
        }
    )
    execution["state"] = f"{stage}_retry_queued"
    execution["reason"] = failure_reason
    _delete_job(batch_api, name=job_name, namespace=job_namespace)
    return {"dataset_id": dataset_id, "state": str(execution["state"])}


def resume_publication_retry(
    entry: Mapping[str, Any],
    execution: dict[str, Any],
    product: Mapping[str, Any],
    *,
    batch_id: str,
    submit: bool,
    batch_api: Any,
    state: str,
) -> dict[str, str]:
    """Submit a replacement publication Job after its previous Job is gone.

    Args:
        entry: Approval-manifest candidate to resume.
        execution: Mutable execution section for that candidate.
        product: Planned orthomosaic product used by the COG renderer.
        batch_id: Durable batch identifier embedded in rendered Job labels.
        submit: Whether this tick may create a missing replacement Job.
        batch_api: Kubernetes BatchV1 API-compatible client.
        state: Queued retry state, either ``workspace_upload_retry_queued`` or
            ``cog_retry_queued``.

    Returns:
        Dataset ID and the retained or newly submitted execution state.

    Raises:
        ValueError: If ``state`` is not a supported publication retry state.
    """

    dataset_id = str(entry["dataset_id"])
    if state == "workspace_upload_retry_queued":
        stage = "workspace_upload"
        job = _build_workspace_upload_job(entry, batch_id=batch_id)
        submitted_state = "workspace_upload_submitted"
    elif state == "cog_retry_queued":
        stage = "cog"
        job = _build_cog_job(entry, product, batch_id=batch_id)
        submitted_state = "cog_submitted"
    else:
        raise ValueError(f"unsupported direct-ODM publication retry state: {state}")
    metadata = dict(job["metadata"])
    job_name = str(metadata["name"])
    job_namespace = str(metadata["namespace"])
    current_job_state = _job_state(batch_api, job_name, namespace=job_namespace)
    if current_job_state == "failed":
        _delete_job(batch_api, name=job_name, namespace=job_namespace)
        return {"dataset_id": dataset_id, "state": state}
    if current_job_state == "missing":
        if not submit:
            return {"dataset_id": dataset_id, "state": state}
        _create_job(batch_api, job)
    elif current_job_state not in {"running", "succeeded"}:
        return {"dataset_id": dataset_id, "state": state}
    execution[f"{stage}_job_name"] = job_name
    execution[f"{stage}_job_namespace"] = job_namespace
    execution.pop("reason", None)
    execution["state"] = submitted_state
    return {"dataset_id": dataset_id, "state": submitted_state}


def register_entry(
    entry: dict[str, Any],
    plan: Mapping[str, Any],
    product: Mapping[str, Any],
    *,
    store_kind: str,
    store_root: str | Path,
    titiler_url: str,
    report_directory: Path,
    write_object: Callable[[Path, Mapping[str, Any]], None],
) -> dict[str, str]:
    """Verify one public COG and register its planned product when evidence is complete.

    Args:
        entry: Mutable approval-manifest candidate.
        plan: Planned direct-ODM outputs for the candidate.
        product: Planned orthomosaic product to verify and register.
        store_kind: Catalog backend selection.
        store_root: Catalog backend root or connection location.
        titiler_url: TiTiler origin used for COG inspection.
        report_directory: Durable report root for verification and registration evidence.
        write_object: Runner-owned atomic JSON writer for report artifacts.

    Returns:
        Dataset ID and resulting publication state.
    """

    execution = entry["execution"]
    dataset_id = str(entry["dataset_id"])
    public_uri = str(product["public_asset_uri"])
    if not _public_asset_is_available(public_uri):
        return {"dataset_id": dataset_id, "state": "awaiting_public_cog"}
    verification = verify_published_cog(public_uri, titiler_url)
    verification_path = (
        report_directory / "direct-odm-batch" / f"{dataset_id}-cog-verification.json"
    )
    write_object(verification_path, verification)
    execution["report_paths"]["cog_verification"] = str(verification_path)
    if verification["status"] != "verified":
        execution["state"] = "awaiting_public_cog"
        execution["reason"] = str(verification["reason"])
        return {"dataset_id": dataset_id, "state": "awaiting_public_cog"}
    store = _catalog_store(store_kind=store_kind, store_root=store_root)
    registration = _register_products(
        plan,
        store,
        report_uri=execution["report_paths"]["plan"],
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: verification["spatial_metadata"],
    )
    registration_path = (
        report_directory / "direct-odm-batch" / f"{dataset_id}-registration.json"
    )
    write_object(registration_path, registration)
    execution["report_paths"]["registration"] = str(registration_path)
    if registration["summary"]["registered_orthomosaic_count"] != 1:
        execution["state"] = "failed"
        execution["reason"] = "derived_stac_registration_failed"
        return {"dataset_id": dataset_id, "state": "failed"}
    execution.pop("reason", None)
    execution["state"] = "completed"
    return {"dataset_id": dataset_id, "state": "completed"}


def verify_published_cog(public_uri: str, titiler_url: str) -> dict[str, Any]:
    """Return public range, spatial, and TiTiler verification evidence for one COG.

    Args:
        public_uri: Public orthomosaic object URL.
        titiler_url: TiTiler origin used for COG metadata inspection.

    Returns:
        Stable verification evidence with ``verified`` or ``pending`` status.
    """

    range_read = _range_read(public_uri)
    if not range_read["ok"]:
        return {
            "public_asset_uri": public_uri,
            "range_read": range_read,
            "reason": "public_cog_range_read_failed",
            "status": "pending",
        }
    titiler_info = _titiler_cog_info(public_uri, titiler_url)
    if titiler_info is None:
        return {
            "public_asset_uri": public_uri,
            "range_read": range_read,
            "reason": "titiler_cog_info_failed",
            "status": "pending",
        }
    spatial_metadata = _public_cog_spatial_metadata(public_uri)
    if spatial_metadata is None:
        return {
            "public_asset_uri": public_uri,
            "range_read": range_read,
            "reason": "public_cog_spatial_inspection_failed",
            "status": "pending",
            "titiler_info": titiler_info,
        }
    return {
        "public_asset_uri": public_uri,
        "range_read": range_read,
        "spatial_metadata": dict(spatial_metadata),
        "status": "verified",
        "titiler_info": titiler_info,
    }


def _range_read(public_uri: str) -> dict[str, Any]:
    """Read the first COG bytes through HTTP range semantics without a full download.

    Args:
        public_uri: Public orthomosaic object URL.

    Returns:
        HTTP status, range header, byte count, and range-read success flag.
    """

    request = Request(public_uri, headers={"Range": "bytes=0-16383"}, method="GET")
    try:
        with urlopen(request, timeout=60) as response:
            body = response.read(16384)
            content_range = response.headers.get("Content-Range", "")
            is_range_response = response.status == 206 and bool(content_range)
            return {
                "bytes_read": len(body),
                "content_range": content_range,
                "http_status": response.status,
                "ok": is_range_response and bool(body),
            }
    except OSError as exc:
        return {"error": type(exc).__name__, "ok": False}


def _titiler_cog_info(public_uri: str, titiler_url: str) -> dict[str, Any] | None:
    """Return TiTiler COG metadata when the published asset is inspectable.

    Args:
        public_uri: Public orthomosaic object URL.
        titiler_url: TiTiler origin used for COG metadata inspection.

    Returns:
        Parsed metadata object, or ``None`` when TiTiler cannot inspect the asset.
    """

    query = urlencode({"url": public_uri})
    request = Request(f"{titiler_url.rstrip('/')}/cog/info?{query}", method="GET")
    try:
        with urlopen(request, timeout=60) as response:
            if not 200 <= response.status < 300:
                return None
            payload = json.loads(response.read().decode("utf-8"))
            return dict(payload) if isinstance(payload, Mapping) else None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


__all__ = [
    "PUBLICATION_AUTO_RETRY_LIMIT",
    "queue_publication_retry",
    "register_entry",
    "resume_publication_retry",
    "verify_published_cog",
]
