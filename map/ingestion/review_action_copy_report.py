"""Build review-action copy/move result rows and summary counts."""

from __future__ import annotations

from typing import Any, Mapping, Sequence


_MOVE_SUCCESS_STATUSES = {"copied", "moved"}


def copy_result_row(
    operation_index: int,
    candidate: Mapping[str, Any],
    operation: Mapping[str, Any],
    *,
    status: str,
    destination_state: str | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """Return one copy/move operation result row.

    Args:
        operation_index: Original selected-operation index used to restore stable row order.
        candidate: Review candidate associated with the copy operation.
        operation: Copy operation payload being reported.
        status: Current operation status label.
        destination_state: Optional destination preflight or copy result state.
        error: Optional error message from copy or source-delete execution.

    Returns:
        JSON-compatible operation result row for the copy/move report.
    """

    result = {
        "_operation_index": operation_index,
        "set_id": candidate.get("set_id"),
        "source_key": operation.get("source_key"),
        "source_etag": operation.get("source_etag"),
        "destination_key": operation.get("destination_key"),
        "status": status,
        **_duplicate_result_fields(candidate),
    }
    if destination_state:
        result["destination_state"] = destination_state
    if error:
        result["error"] = error
    return result


def _duplicate_result_fields(candidate: Mapping[str, Any]) -> dict[str, Any]:
    """Return duplicate-set fields for copy/move report rows when present."""

    metadata = candidate.get("metadata")
    if not isinstance(metadata, Mapping) or not metadata.get("duplicate_set_count"):
        return {}
    return {
        "duplicate_set_count": metadata.get("duplicate_set_count"),
        "duplicate_set_index": metadata.get("duplicate_set_index"),
        "duplicate_set_same_block": metadata.get("duplicate_set_same_block"),
        "duplicate_set_block_id": metadata.get("duplicate_set_block_id"),
        "duplicate_set_paths": list(metadata.get("duplicate_set_paths") or []),
    }


def copy_move_summary(
    operations: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    selected: list[tuple[Mapping[str, Any], Mapping[str, Any]]],
    results: Sequence[Mapping[str, Any]],
    *,
    triggered: bool,
) -> dict[str, int]:
    """Build copy/move status counts for guarded review-action execution.

    Args:
        operations: Full approved copy-operation list before max-operation limiting.
        selected: Operations selected for this run.
        results: Copy/move operation result rows.
        triggered: Whether copy/tagging was requested for this report.

    Returns:
        Summary counts used by operator-facing copy/move reports.
    """

    return {
        "approved_operation_count": len(operations),
        "selected_operation_count": len(selected) if triggered else 0,
        "executed_operation_count": sum(
            1 for item in results if item["status"] in _MOVE_SUCCESS_STATUSES
        ),
        "moved_operation_count": sum(1 for item in results if item["status"] == "moved"),
        "copied_operation_count": sum(1 for item in results if item["status"] == "copied"),
        "dry_run_operation_count": sum(1 for item in results if item["status"] == "dry_run"),
        "failed_operation_count": sum(1 for item in results if item["status"] == "failed"),
        "skipped_operation_count": len(operations) - len(selected),
        "source_deleted_operation_count": sum(
            1 for item in results if item.get("source_delete_status") == "deleted"
        ),
        "source_already_absent_operation_count": sum(
            1 for item in results if item.get("source_delete_status") == "already_absent"
        ),
    }


__all__ = ["copy_move_summary", "copy_result_row"]
