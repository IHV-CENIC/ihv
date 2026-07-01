"""Tests for review-action copy operation grouping policy."""

from __future__ import annotations

from map.ingestion.review_action_copy_groups import copy_move_groups


def test_copy_move_groups_preserve_source_order_and_delete_only_complete_selection() -> None:
    """A source is delete-ready only when every approved copy for that source is selected."""

    all_operations = [
        _copy_operation("set-a", "source-a", "dest-a-1"),
        _copy_operation("set-b", "source-b", "dest-b"),
        _copy_operation("set-a", "source-a", "dest-a-2"),
    ]
    selected = all_operations[:2]

    groups = copy_move_groups(selected, all_operations)

    assert [group["source_key"] for group in groups] == ["source-a", "source-b"]
    assert groups[0]["delete_source"] is False
    assert groups[1]["delete_source"] is True
    assert [item[0] for item in groups[0]["items"]] == [0]
    assert [item[0] for item in groups[1]["items"]] == [1]


def test_copy_move_groups_allow_same_size_duplicate_destinations() -> None:
    """Same-size duplicate destinations should be marked for idempotent source cleanup."""

    all_operations = [
        _copy_operation("primary", "source-a", "dest-shared", size=100),
        _copy_operation("duplicate", "source-b", "dest-shared", size=100),
    ]

    groups = copy_move_groups(all_operations, all_operations)

    grouped_operations = [
        operation
        for group in groups
        for _, _, operation in group["items"]
    ]
    assert all(
        operation.get("allow_existing_destination_size_match") is True
        for operation in grouped_operations
    )


def test_copy_move_groups_reject_mixed_size_duplicate_destinations() -> None:
    """Duplicate destinations with mixed sizes still need normal conflict handling."""

    all_operations = [
        _copy_operation("small", "source-a", "dest-shared", size=100),
        _copy_operation("large", "source-b", "dest-shared", size=101),
    ]

    groups = copy_move_groups(all_operations, all_operations)

    grouped_operations = [
        operation
        for group in groups
        for _, _, operation in group["items"]
    ]
    assert all(
        "allow_existing_destination_size_match" not in operation
        for operation in grouped_operations
    )


def _copy_operation(
    set_id: str,
    source_key: str,
    destination_key: str,
    *,
    size: int | None = None,
) -> tuple[dict[str, str], dict[str, object]]:
    """Build one candidate/operation pair for grouping tests."""

    operation: dict[str, object] = {
        "source_key": source_key,
        "destination_key": destination_key,
    }
    if size is not None:
        operation["size"] = size
    return ({"set_id": set_id}, operation)
