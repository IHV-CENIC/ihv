"""Select approved sorting candidates and build guarded rollback delete plans."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from scripts.s3_uri import s3_uri as _s3_uri


def approved_candidates(approval_plan: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Select explicitly approved candidates from an approval manifest.

    Args:
        approval_plan: Sorting approval manifest containing candidate entries.

    Returns:
        Approved candidate mappings in manifest order.
    """

    return [
        item
        for item in approval_plan.get("approval_candidates", [])
        if (item.get("approval") or {}).get("status") == "approved"
    ]


def build_rollback_operations(
    candidates: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Build guarded destination-delete plans for approved candidates.

    Args:
        candidates: Approved candidates containing copy and generated-object plans.

    Returns:
        Destination-copy deletes followed by generated-lineage-marker deletes, preserving
        candidate and operation order.
    """

    copy_rollbacks = [
        _rollback_operation(candidate, operation)
        for candidate in candidates
        for operation in candidate.get("copy_operations", [])
    ]
    marker_rollbacks = [
        _generated_marker_rollback_operation(candidate, marker)
        for candidate in candidates
        for marker in candidate.get("generated_objects", [])
    ]
    return [*copy_rollbacks, *marker_rollbacks]


def _rollback_operation(
    candidate: Mapping[str, Any],
    operation: Mapping[str, Any],
) -> dict[str, Any]:
    """Build one guarded destination-copy rollback operation.

    Args:
        candidate: Approved candidate that owns the copy plan.
        operation: Copy plan whose destination should be deleted during rollback.

    Returns:
        Destination-delete plan carrying the original source identity and ETag.
    """

    return {
        "set_id": candidate.get("set_id"),
        "action": "delete_destination_copy",
        "destination_uri": operation.get("destination_uri"),
        "destination_key": operation.get("destination_key"),
        "source_uri": operation.get("source_uri"),
        "source_key": operation.get("source_key"),
        "source_etag": operation.get("source_etag"),
        "preflight_checks": [
            "source object still exists with the recorded ETag",
            "destination object matches the approved copy destination",
        ],
    }


def _generated_marker_rollback_operation(
    candidate: Mapping[str, Any],
    marker: Mapping[str, Any],
) -> dict[str, Any]:
    """Build a guarded rollback operation for one generated lineage marker.

    Args:
        candidate: Approved candidate that owns the marker plan.
        marker: Generated-object plan whose destination should be deleted.

    Returns:
        Marker-delete plan guarded by the first approved source-copy identity.
    """

    first_copy = next(iter(candidate.get("copy_operations") or []), {})
    bucket = str((candidate.get("destination") or {}).get("bucket") or "")
    destination_key = str(marker.get("destination_key") or "")
    return {
        "set_id": candidate.get("set_id"),
        "action": "delete_generated_lineage_marker",
        "destination_uri": _s3_uri(bucket, destination_key),
        "destination_key": destination_key,
        "source_uri": first_copy.get("source_uri"),
        "source_key": first_copy.get("source_key"),
        "source_etag": first_copy.get("source_etag"),
        "preflight_checks": [
            "source object still exists with the recorded ETag",
            "generated lineage marker destination exists",
        ],
    }


__all__ = ["approved_candidates", "build_rollback_operations"]
