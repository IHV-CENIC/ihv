"""Tests for review-action copy/move report helpers."""

from __future__ import annotations

from map.ingestion.review_action_copy_report import copy_move_summary, copy_result_row


def test_copy_result_row_keeps_stable_required_and_optional_fields() -> None:
    """Result rows should include optional destination state and errors only when present."""

    row = copy_result_row(
        3,
        {"set_id": "set-1"},
        {
            "source_key": "unsorted/file.jpg",
            "source_etag": "etag-1",
            "destination_key": "sorted/file.jpg",
        },
        status="copied",
        destination_state="copied",
    )

    assert row == {
        "_operation_index": 3,
        "set_id": "set-1",
        "source_key": "unsorted/file.jpg",
        "source_etag": "etag-1",
        "destination_key": "sorted/file.jpg",
        "status": "copied",
        "destination_state": "copied",
    }

    failed = copy_result_row(
        4,
        {"set_id": "set-2"},
        {"source_key": "unsorted/bad.jpg", "destination_key": "sorted/bad.jpg"},
        status="failed",
        error="copy failed",
    )

    assert failed["error"] == "copy failed"
    assert "destination_state" not in failed


def test_copy_result_row_includes_duplicate_candidate_metadata() -> None:
    """Duplicate-set context should survive into copy/move operation reports."""

    row = copy_result_row(
        0,
        {
            "set_id": "set-1",
            "metadata": {
                "duplicate_set_count": 2,
                "duplicate_set_index": 1,
                "duplicate_set_same_block": True,
                "duplicate_set_block_id": "H4",
                "duplicate_set_paths": ["A", "B"],
            },
        },
        {"source_key": "unsorted/a.jpg", "destination_key": "sorted/a.jpg"},
        status="moved",
    )

    assert row["duplicate_set_count"] == 2
    assert row["duplicate_set_index"] == 1
    assert row["duplicate_set_same_block"] is True
    assert row["duplicate_set_block_id"] == "H4"
    assert row["duplicate_set_paths"] == ["A", "B"]


def test_copy_move_summary_counts_operator_statuses() -> None:
    """Summary counts should distinguish selected, moved, copied, and failed rows."""

    operations = [
        _operation("set-a"),
        _operation("set-b"),
        _operation("set-c"),
        _operation("set-d"),
    ]
    selected = operations[:3]
    results = [
        {"status": "moved", "source_delete_status": "deleted"},
        {"status": "copied", "source_delete_status": "not_selected_for_delete"},
        {"status": "failed"},
    ]

    assert copy_move_summary(
        operations,
        selected,
        results,
        triggered=True,
    ) == {
        "approved_operation_count": 4,
        "selected_operation_count": 3,
        "executed_operation_count": 2,
        "moved_operation_count": 1,
        "copied_operation_count": 1,
        "dry_run_operation_count": 0,
        "failed_operation_count": 1,
        "skipped_operation_count": 1,
        "source_deleted_operation_count": 1,
        "source_already_absent_operation_count": 0,
    }


def test_copy_move_summary_keeps_untriggered_selection_zero() -> None:
    """Untriggered reports should not expose selected operations as runnable rows."""

    operations = [_operation("set-a")]

    assert (
        copy_move_summary(
            operations,
            operations,
            [],
            triggered=False,
        )["selected_operation_count"]
        == 0
    )


def _operation(set_id: str) -> tuple[dict[str, str], dict[str, str]]:
    """Build one candidate/operation pair for summary tests."""

    return (
        {"set_id": set_id},
        {
            "source_key": f"unsorted/{set_id}.jpg",
            "destination_key": f"sorted/{set_id}.jpg",
        },
    )
