"""Send direct-ODM entries that the coverage review failed back to registration.

A failed coverage review leaves the public COG and the ODM outputs in place. After we change
the review, ``requeue_publications`` sets each named entry back to ``awaiting_public_cog``. The
next batch tick then checks the public COG, the geometry, and the coverage again, and registers
the map when they pass. No ODM, upload, or COG Job runs again, and no object is deleted.

The Dagster job ``map_direct_odm_requeue_publication_job`` calls it. That job carries the
manifest run tag, so it never writes the manifest together with the batch tick.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from common.io.json_helpers import (
    load_json_object as _load_json_object,
    write_json_object_atomically as _write_json_object_atomically,
)
from common.values.time_helpers import utc_now_iso as _utc_now_iso
from ingestion.odm.direct import retry_policy

_REQUEUED_STATE = "awaiting_public_cog"


def requeue_publications(
    dataset_ids: Sequence[str],
    *,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    approved_by: str,
    reason: str,
    active_runs: Callable[[], Sequence[str]],
    requeued_at: str | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Set each failed entry back to registration when its coverage review failed it.

    An entry qualifies when it has failed, and its coverage review report exists, failed,
    and gives the reason that the entry records. A refused entry does not stop the others.

    Args:
        dataset_ids: IDs of the manifest entries to requeue.
        approval_manifest_path: Durable direct-ODM approval manifest.
        report_root: Root for the operator audits.
        approved_by: Who approves the requeue.
        reason: Why we requeue the entries.
        active_runs: Returns the IDs of other active runs that write the manifest.
        requeued_at: Optional UTC timestamp for deterministic output.

    Returns:
        ``requeued`` with the ID, earlier reason, state, and audit of each entry, and
        ``refused`` with the ID and reason of each refusal.

    Raises:
        ValueError: If the approver or reason is empty, or another manifest run is active.
    """

    approved_by, reason = approved_by.strip(), reason.strip()
    if not approved_by or not reason:
        raise ValueError("a publication requeue needs an approver and a reason")
    others = list(active_runs())
    if others:
        raise ValueError(f"a direct-ODM manifest run is active: {', '.join(others)}")
    manifest_path = Path(approval_manifest_path)
    manifest = _load_json_object(manifest_path)
    at = requeued_at or _utc_now_iso(timespec="seconds")
    summary: dict[str, list[dict[str, Any]]] = {"requeued": [], "refused": []}
    for dataset_id in dataset_ids:
        try:
            execution = _failed_by_coverage(manifest, dataset_id)
        except ValueError as error:
            summary["refused"].append({"dataset_id": dataset_id, "reason": str(error)})
            continue
        previous = str(execution.pop("reason"))
        execution["state"] = _REQUEUED_STATE
        audit = retry_policy.operator_audit_path(
            report_root, "publication-requeue-audits", at, dataset_id
        )
        execution.setdefault("publication_requeues", []).append(
            {
                "approved_by": approved_by,
                "at": at,
                "audit": str(audit),
                "previous_reason": previous,
                "reason": reason,
            }
        )
        summary["requeued"].append(
            {
                "dataset_id": dataset_id,
                "previous_reason": previous,
                "state": _REQUEUED_STATE,
                "audit": str(audit),
            }
        )
    if summary["requeued"]:
        _write_json_object_atomically(manifest_path, manifest)
        for item in summary["requeued"]:
            _write_json_object_atomically(
                Path(item["audit"]),
                {
                    **item,
                    "approved_by": approved_by,
                    "at": at,
                    "manifest": str(manifest_path),
                    "operation": "direct_odm_publication_requeued",
                    "reason": reason,
                },
            )
    return summary


def _failed_by_coverage(manifest: Mapping[str, Any], dataset_id: str) -> dict[str, Any]:
    """Return the execution of one entry that its failed coverage review holds.

    Raises:
        ValueError: If the manifest has no single entry of the ID, the entry has not failed,
            or its coverage review report is missing, did not fail, or gives another reason.
    """

    entry = retry_policy.manifest_entry(manifest, dataset_id)
    execution = entry.get("execution")
    if not isinstance(execution, dict) or execution.get("state") != "failed":
        raise ValueError(f"the entry has not failed: {dataset_id}")
    path = dict(execution.get("report_paths") or {}).get("cog_coverage_review")
    if not path:
        raise ValueError(f"the entry has no coverage review: {dataset_id}")
    try:
        review = _load_json_object(Path(str(path)))
    except (OSError, ValueError) as error:
        raise ValueError(f"the coverage review does not read: {path}: {error}") from error
    if review.get("status") != "failed" or review.get("reason") != execution.get("reason"):
        raise ValueError(
            f"the coverage review did not fail the entry: {dataset_id} failed with"
            f" {execution.get('reason')!r}, and the review is {review.get('status')!r}"
            f" with {review.get('reason')!r}"
        )
    return execution


__all__ = ["requeue_publications"]
