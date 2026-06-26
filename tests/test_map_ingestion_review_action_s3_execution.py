"""Tests for review-action S3 execution and rollback behavior."""

from __future__ import annotations

import subprocess

from map.ingestion.review_action_s3 import run_copy_tagging_request, run_rollback_request


def _single_operation_approval(
    source_key: str,
    destination_key: str,
    *,
    set_id: str = "m3m-2026-03-25-dji-001",
    size: int | None = None,
    source_etag: str = "etag-jpg",
) -> dict:
    """Build a minimal approved copy-operation payload for execution tests.

    Args:
        source_key: S3 key that the operation should copy from unsorted storage.
        destination_key: S3 key that the operation should copy into sorted storage.
        set_id: Review candidate identifier attached to the operation.
        size: Optional source size used by same-size duplicate and rerun checks.
        source_etag: Source ETag recorded in the approval payload.

    Returns:
        Approval payload accepted by ``run_copy_tagging_request``.
    """

    operation = {
        "source_key": source_key,
        "source_etag": source_etag,
        "destination_key": destination_key,
        "copy_tags": {"ihv:sorting-status": "approved"},
    }
    if size is not None:
        operation["size"] = size
    return {
        "approval_candidates": [
            {
                "set_id": set_id,
                "approval": {"status": "approved"},
                "destination": {"bucket": "ihv-cenic"},
                "copy_operations": [operation],
            }
        ]
    }


def test_copy_tagging_execution_uses_s3_preflights(monkeypatch) -> None:
    """Executing copy/tagging should verify copies and delete accepted sources."""

    monkeypatch.setenv("S3_ENDPOINT_URL", "https://s3.example.test")
    calls: list[list[str]] = []
    copied_destinations: set[str] = set()
    deleted_sources: set[str] = set()
    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
    destination_key = "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG"

    def runner(args):
        """Record AWS CLI calls and fake copy/tagging preflight responses."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        if "head-object" in args:
            if key in copied_destinations:
                return subprocess.CompletedProcess(
                    args,
                    0,
                    '{"ETag": "etag-jpg", "ContentLength": 20}',
                    "",
                )
            return subprocess.CompletedProcess(args, 1, "", "not found")
        if "copy-object" in args:
            copied_destinations.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    result = run_copy_tagging_request(
        _single_operation_approval(source_key, destination_key),
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert result["summary"]["moved_operation_count"] == 1
    assert any(
        "--endpoint-url" in call and "https://s3.example.test" in call for call in calls
    )
    assert any("copy-object" in call for call in calls)
    assert any("delete-object" in call and source_key in call for call in calls)
    assert result["operations"][0]["status"] == "moved"


def test_copy_tagging_execution_treats_matching_destination_as_move_ready() -> None:
    """Reruns should delete the source when an earlier apply already copied it."""

    calls: list[list[str]] = []
    deleted_sources: set[str] = set()
    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
    destination_key = "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG"

    def runner(args):
        """Record AWS CLI calls and fake an existing matching destination."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        if "head-object" in args:
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    result = run_copy_tagging_request(
        _single_operation_approval(source_key, destination_key),
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert result["summary"]["moved_operation_count"] == 1
    assert not any("copy-object" in call for call in calls)
    assert any("delete-object" in call and source_key in call for call in calls)


def test_copy_tagging_execution_is_idempotent_after_source_move() -> None:
    """Reruns should succeed when the source is gone but the destination matches."""

    calls: list[list[str]] = []
    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"

    def runner(args):
        """Record AWS CLI calls and fake an already-moved source object."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            return subprocess.CompletedProcess(args, 1, "", "not found")
        if "head-object" in args:
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        return subprocess.CompletedProcess(args, 0, "{}", "")

    result = run_copy_tagging_request(
        _single_operation_approval(
            source_key,
            "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG",
            size=20,
        ),
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert result["summary"]["source_already_absent_operation_count"] == 1
    assert result["operations"][0]["source_delete_status"] == "already_absent"
    assert not any("delete-object" in call for call in calls)


def test_copy_tagging_deletes_duplicate_source_after_all_destinations() -> None:
    """Split-style duplicate source keys should be deleted once after every copy."""

    calls: list[list[str]] = []
    copied_destinations: set[str] = set()
    deleted_sources: set[str] = set()
    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"

    def runner(args):
        """Record AWS CLI calls for a duplicate-source move group."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        if "head-object" in args:
            if key in copied_destinations:
                return subprocess.CompletedProcess(
                    args,
                    0,
                    '{"ETag": "etag-jpg", "ContentLength": 20}',
                    "",
                )
            return subprocess.CompletedProcess(args, 1, "", "not found")
        if "copy-object" in args:
            copied_destinations.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    approval = {
        "approval_candidates": [
            _single_operation_approval(
                source_key,
                "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG",
                set_id="m3m-2026-03-25-dji-001-split-h4",
            )["approval_candidates"][0],
            _single_operation_approval(
                source_key,
                "IHV_UPLOAD/_sorted_data/BLOCKS/H5/file.JPG",
                set_id="m3m-2026-03-25-dji-001-split-h5",
            )["approval_candidates"][0],
        ]
    }

    result = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    copy_indexes = [index for index, call in enumerate(calls) if "copy-object" in call]
    delete_indexes = [index for index, call in enumerate(calls) if "delete-object" in call]
    assert result["summary"]["moved_operation_count"] == 2
    assert len(copy_indexes) == 2
    assert len(delete_indexes) == 1
    assert delete_indexes[0] > max(copy_indexes)


def test_copy_tagging_deletes_same_size_duplicate_destination_source() -> None:
    """Duplicate source folders can share one sorted destination with the same size."""

    calls: list[list[str]] = []
    deleted_sources: set[str] = set()
    primary_source = "IHV_UPLOAD/_unsorted/Mini/2026-1-8/DCIM/DJI_001/file.MP4"
    duplicate_source = "IHV_UPLOAD/_unsorted/Mini/2026-01-08/DCIM/DJI_001/file.MP4"
    destination_key = "IHV_UPLOAD/_sorted_data/BLOCKS/I/2026-01-08/mini/DJI_001/file.MP4"

    def runner(args):
        """Record AWS CLI calls for duplicate source folders targeting one destination."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key in {primary_source, duplicate_source}:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
            etag = "etag-primary" if key == primary_source else "etag-duplicate"
            return subprocess.CompletedProcess(
                args,
                0,
                f'{{"ETag": "{etag}", "ContentLength": 100}}',
                "",
            )
        if "head-object" in args:
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-primary", "ContentLength": 100}',
                "",
            )
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    approval = {
        "approval_candidates": [
            _single_operation_approval(
                primary_source,
                destination_key,
                set_id="mini-primary",
                size=100,
                source_etag="etag-primary",
            )["approval_candidates"][0],
            _single_operation_approval(
                duplicate_source,
                destination_key,
                set_id="mini-duplicate",
                size=100,
                source_etag="etag-duplicate",
            )["approval_candidates"][0],
        ]
    }

    result = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    assert result["summary"]["moved_operation_count"] == 2
    assert result["summary"]["source_deleted_operation_count"] == 2
    assert {item["source_key"] for item in result["operations"]} == {
        primary_source,
        duplicate_source,
    }
    assert any(
        item.get("destination_state") == "existing_same_size_destination"
        for item in result["operations"]
    )
    assert any("delete-object" in call and duplicate_source in call for call in calls)


def test_rollback_execution_verifies_source_and_deletes_destination() -> None:
    """Executing rollback should verify source ETag before deleting destination copies."""

    calls: list[list[str]] = []

    def runner(args):
        """Record AWS CLI calls and fake rollback preflight responses."""

        calls.append(list(args))
        if "head-object" in args and "_unsorted/" in args[-1]:
            return subprocess.CompletedProcess(args, 0, '{"ETag": "etag-jpg"}', "")
        if "head-object" in args:
            return subprocess.CompletedProcess(args, 0, '{"ETag": "dest-etag"}', "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    rollback = {
        "rollback_operations": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/file.JPG",
                "destination_key": "IHV_UPLOAD/_sorted_data/file.JPG",
                "source_key": (
                    "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                    "DJI_20260325150238_0001_D.JPG"
                ),
                "source_etag": "etag-jpg",
            }
        ]
    }

    result = run_rollback_request(
        rollback,
        trigger_rollback=True,
        execute_rollback=True,
        runner=runner,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert any("delete-object" in call for call in calls)
