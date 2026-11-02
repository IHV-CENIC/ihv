"""Queue explicitly approved metadata retries without bypassing native identity or capacity."""

from collections.abc import Callable
from copy import deepcopy
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from common.json_helpers import load_json_object, write_json_object_atomically
from common.time_helpers import utc_now_iso
from ingestion import direct_odm_batch_kubernetes as transport
from ingestion.direct_odm_batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE,
)
from ingestion.direct_odm_batch_retries import build_retry_processor
from ingestion.direct_odm_metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    odm_retry_metadata_job_name,
)
from ingestion.direct_odm_retry_policy import failed_retry_stage, retry_token_was_used

from ingestion.prepared_metadata_retry_jobs import (
    mapping as _mapping,
    read_job as _read,
    fingerprint as _fingerprint,
    verify_admission,
)

QUEUED_STATE = "odm_metadata_retry_queued"
_REQUEST = "prepared_metadata_retry_request"
_RESULT = "prepared_metadata_retry_result"


@dataclass(frozen=True)
class MetadataRetryApproval:
    """Bind one operator decision to successful metadata and the reviewed processor body."""

    retry_token: str
    metadata_job_uid: str
    processor_sha256: str
    reason: str
    approved_by: str
    excluded_node: str | None = None


def _digest(value: Any) -> str:
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def _inputs(entry: dict[str, Any]) -> str:
    return _digest({k: v for k, v in entry.items() if k != "execution"})


def _metadata(api: Any, entry: dict[str, Any], approval: dict[str, Any]) -> dict[str, Any]:
    name = odm_retry_metadata_job_name(str(entry["dataset_id"]), approval["retry_token"])
    job = _read(api, name)
    if job is None or job["metadata"]["uid"] != approval["metadata_job_uid"]:
        raise ValueError("Approved metadata UID differs")
    status = job.get("status", {})
    if (
        status.get("succeeded") != 1
        or status.get("active")
        or status.get("terminating")
        or not any(
            c.get("type") == "Complete" and c.get("status") == "True"
            for c in status.get("conditions", [])
        )
    ):
        raise ValueError("Approved metadata is not complete")
    return job


def _processor(
    entry: dict[str, Any], approval: dict[str, Any], previous: dict[str, Any]
) -> dict[str, Any]:
    job = build_retry_processor(
        entry,
        retry_token=approval["retry_token"],
        previous_job_name=previous["odm_metadata_job_name"],
        metadata_job_name=odm_retry_metadata_job_name(
            str(entry["dataset_id"]), approval["retry_token"]
        ),
        excluded_node=approval["excluded_node"],
    )
    if _digest(job) != approval["processor_sha256"]:
        raise ValueError("Approved retry processor differs")
    return job


def _request(entry: dict[str, Any]) -> dict[str, Any]:
    request = entry["execution"][_REQUEST]
    if request.get("schema") != 1 or _digest(
        {k: v for k, v in request.items() if k != "sha256"}
    ) != request.get("sha256"):
        raise ValueError("Retry approval record differs")
    if _inputs(entry) != request["inputs_sha256"]:
        raise ValueError("Retry source inputs differ")
    if entry["execution"].get("state") == QUEUED_STATE:
        current, previous = entry["execution"], request["previous_execution"]
        for key in [
            "odm_metadata_job_name",
            "odm_metadata_job_namespace",
            "odm_metadata_job_uid",
            "odm_metadata_orientation_version",
            "direct_odm_job_name",
            "direct_odm_job_uid",
            "retry_history",
            "job_identity_history",
            "reason",
        ]:
            if current.get(key) != previous.get(key):
                raise ValueError("Failed metadata identity or history differs")
    return request


def queue_prepared_metadata_retry(
    entry: dict[str, Any],
    approval: MetadataRetryApproval,
    *,
    batch_api: Any,
    queued_at: str | None = None,
) -> dict[str, str]:
    """Approve one prepared local metadata retry without creating a processor.

    The caller persists the returned entry under its existing writer guard. The native
    BatchV1 client must support server dry-run. Ordinary metadata admission is unchanged.
    """
    decision = asdict(approval)
    for key in [
        "retry_token",
        "metadata_job_uid",
        "processor_sha256",
        "reason",
        "approved_by",
    ]:
        value = decision[key]
        if not isinstance(value, str) or not value or value != value.strip():
            raise ValueError("Retry approval fields are invalid")
    execution = entry["execution"]
    if execution.get("state") == QUEUED_STATE:
        current = _request(entry)
        if current["approval"] != decision:
            raise ValueError("A different retry is already queued")
        return {"dataset_id": str(entry["dataset_id"]), "state": QUEUED_STATE}
    if (
        entry.get("workspace_mode") != "node_local"
        or execution.get("state") != "failed"
        or failed_retry_stage(execution, str(entry["dataset_id"])) != "odm_metadata"
        or retry_token_was_used(execution, approval.retry_token)
    ):
        raise ValueError("A failed local metadata attempt is required")
    if (
        transport.job_namespace(execution, "odm_metadata_job_namespace")
        != DIRECT_ODM_JOB_NAMESPACE
    ):
        raise ValueError("Failed metadata namespace differs")
    previous = deepcopy(execution)
    old_uid = previous.get("odm_metadata_job_uid")
    if not isinstance(old_uid, str) or not old_uid:
        raise ValueError("Failed metadata UID is missing")
    old = _read(batch_api, previous["odm_metadata_job_name"])
    if old is not None and (
        old["metadata"]["uid"] != old_uid
        or old.get("status", {}).get("active")
        or old.get("status", {}).get("terminating")
        or not any(
            c.get("type") == "Failed" and c.get("status") == "True"
            for c in old.get("status", {}).get("conditions", [])
        )
    ):
        raise ValueError("Original metadata failure differs")
    _metadata(batch_api, entry, decision)
    job = _processor(entry, decision, previous)
    if _read(batch_api, job["metadata"]["name"]) is not None:
        raise ValueError("Retry processor already exists")
    admitted = _mapping(
        batch_api.create_namespaced_job(
            namespace=DIRECT_ODM_JOB_NAMESPACE,
            body=deepcopy(job),
            dry_run="All",
            _request_timeout=(3, 20),
        )
    )
    verify_admission(admitted, job)
    request = {
        "schema": 1,
        "approval": decision,
        "previous_execution": previous,
        "inputs_sha256": _inputs(entry),
        "admitted_spec_sha256": _fingerprint(admitted),
        "queued_at": queued_at or utc_now_iso(timespec="seconds"),
    }
    request["sha256"] = _digest(request)
    execution.update(state=QUEUED_STATE, **{_REQUEST: request})
    return {"dataset_id": str(entry["dataset_id"]), "state": QUEUED_STATE}


def _adopt(
    entry: dict[str, Any],
    request: dict[str, Any],
    job: dict[str, Any],
    metadata: dict[str, Any],
) -> None:
    execution = entry["execution"]
    approval, previous = request["approval"], request["previous_execution"]
    if _fingerprint(job) != request["admitted_spec_sha256"]:
        raise ValueError("Existing retry processor configuration differs")
    transport.record_job_identity(execution, metadata, stage="odm_metadata")
    execution["odm_metadata_job_uid"] = metadata["metadata"]["uid"]
    transport.record_job_identity(execution, job, stage="direct_odm")
    execution["direct_odm_job_uid"] = job["metadata"]["uid"]
    at = utc_now_iso(timespec="seconds")
    execution.update(
        state="local_odm_submitted",
        requeued_at=at,
        requeue_reason=approval["reason"],
        odm_metadata_retry_token=approval["retry_token"],
        odm_metadata_orientation_version=ORIENTATION_PREFLIGHT_VERSION,
    )
    execution.pop("reason", None)
    execution.pop("waiting_for_processor_capacity", None)
    execution.setdefault("retry_history", []).append(
        {
            "at": at,
            "job_name": job["metadata"]["name"],
            "job_namespace": DIRECT_ODM_JOB_NAMESPACE,
            "job_uid": job["metadata"]["uid"],
            "previous_stage": "odm_metadata",
            "previous_job_name": previous["odm_metadata_job_name"],
            "previous_job_namespace": DIRECT_ODM_JOB_NAMESPACE,
            "previous_job_uid": previous["odm_metadata_job_uid"],
            "previous_reason": previous.get("reason"),
            "previous_state": "failed",
            "previous_metadata_orientation_version": previous[
                "odm_metadata_orientation_version"
            ],
            "retry_token": approval["retry_token"],
            "metadata_retry_token": approval["retry_token"],
            "metadata_job_name": metadata["metadata"]["name"],
            "metadata_job_uid": metadata["metadata"]["uid"],
            "reason": approval["reason"],
            "approved_by": approval["approved_by"],
            "reused_cephfs_workspace": False,
        }
    )
    execution[_RESULT] = {
        "processor_uid": job["metadata"]["uid"],
        "approval_sha256": request["sha256"],
        "creator": job["metadata"].get("annotations", {}).get("nrp.ai/username"),
    }


def advance_prepared_metadata_retry(
    entry: dict[str, Any], *, context: Any, can_admit: Callable[[str], bool]
) -> dict[str, str]:
    """Admit a prepared retry at capacity and reconcile its exact interrupted submission."""
    request = _request(entry)
    approval = request["approval"]
    metadata = _metadata(context.batch_api, entry, approval)
    job = _processor(entry, approval, request["previous_execution"])
    existing = _read(context.batch_api, job["metadata"]["name"])
    if not context.submit:
        return {"dataset_id": str(entry["dataset_id"]), "state": QUEUED_STATE}
    intent = (
        Path(context.report_directory)
        / "metadata-retry-submissions"
        / (request["sha256"] + ".json")
    )
    if existing is None:
        if not can_admit(job["metadata"]["name"]):
            entry["execution"]["waiting_for_processor_capacity"] = True
            return {"dataset_id": str(entry["dataset_id"]), "state": QUEUED_STATE}
        if intent.exists():
            raise ValueError("Retry creation outcome needs reconciliation")
        write_json_object_atomically(
            intent,
            {
                "schema": 1,
                "approval_sha256": request["sha256"],
                "admitted_spec_sha256": request["admitted_spec_sha256"],
                "job_name": job["metadata"]["name"],
                "at": utc_now_iso(timespec="seconds"),
            },
        )
        try:
            existing = _mapping(
                context.batch_api.create_namespaced_job(
                    namespace=DIRECT_ODM_JOB_NAMESPACE,
                    body=deepcopy(job),
                    _request_timeout=(3, 20),
                )
            )
        except Exception as exc:
            if getattr(exc, "status", None) != 409:
                raise
            existing = _read(context.batch_api, job["metadata"]["name"])
        if existing is None:
            raise ValueError("Retry creation response is missing")
    if not intent.is_file():
        raise ValueError("Retry submission intent is missing")
    recorded = load_json_object(intent)
    if (
        recorded.get("schema") != 1
        or recorded.get("approval_sha256") != request["sha256"]
        or recorded.get("admitted_spec_sha256") != request["admitted_spec_sha256"]
        or recorded.get("job_name") != job["metadata"]["name"]
    ):
        raise ValueError("Retry submission intent differs")
    _adopt(entry, request, existing, metadata)
    return {"dataset_id": str(entry["dataset_id"]), "state": str(entry["execution"]["state"])}


def observe_prepared_retry(
    entry: dict[str, Any], *, batch_api: Any
) -> transport.DirectOdmJobObservation:
    """Observe the exact admitted retry UID and configuration through processing and upload."""
    request = _request(entry)
    result = entry["execution"][_RESULT]
    execution, approval = entry["execution"], request["approval"]
    if (
        execution.get("direct_odm_job_namespace") != DIRECT_ODM_JOB_NAMESPACE
        or execution.get("direct_odm_job_uid") != result["processor_uid"]
        or execution.get("odm_metadata_job_namespace") != DIRECT_ODM_JOB_NAMESPACE
        or execution.get("odm_metadata_job_uid") != approval["metadata_job_uid"]
        or execution.get("odm_metadata_job_name")
        != odm_retry_metadata_job_name(str(entry["dataset_id"]), approval["retry_token"])
        or execution.get("odm_metadata_orientation_version") != ORIENTATION_PREFLIGHT_VERSION
        or execution.get("odm_metadata_retry_token") != approval["retry_token"]
    ):
        raise ValueError("Admitted retry provenance differs")
    name = execution["direct_odm_job_name"]
    job = _read(batch_api, name)
    state: transport.DirectOdmJobState
    if job is None:
        state = "missing"
    else:
        if (
            result["approval_sha256"] != request["sha256"]
            or job["metadata"]["uid"] != result["processor_uid"]
            or _fingerprint(job) != request["admitted_spec_sha256"]
        ):
            raise ValueError("Admitted retry processor identity differs")
        status = job.get("status", {})
        state = (
            "succeeded"
            if status.get("succeeded")
            else "failed"
            if status.get("failed")
            else "running"
        )
    return transport.DirectOdmJobObservation(
        transport.DirectOdmJobIdentity(name, DIRECT_ODM_JOB_NAMESPACE), state
    )
