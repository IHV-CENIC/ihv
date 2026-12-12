"""Regression tests for sorted-mismatch destination backup safety."""

from __future__ import annotations

from typing import Any

import pytest
from ingestion.sorting.mismatch import contracts as sorted_mismatch_contracts
from ingestion.sorting.mismatch import (
    destination_preflight as sorted_mismatch_destination_preflight,
)
from ingestion.sorting.mismatch import execution_context as sorted_mismatch_execution_context
from ingestion.sorting.mismatch import s3_transport
from ingestion.sorting.mismatch import s3_verification
from ingestion.sorting.mismatch.contracts import SortedMismatchS3Root


@pytest.mark.parametrize(
    ("execute", "failure_index"),
    [(False, None), (True, None), (True, 0), (True, 1), (True, 2), (True, 3)],
    ids=["dry-run", "success", "file-copy", "file-verify", "marker-copy", "marker-verify"],
)
def test_destination_preflight_backs_up_copy_and_marker_conflicts(
    monkeypatch: Any,
    execute: bool,
    failure_index: int | None,
) -> None:
    """Preserve backup order, dry runs, and failure evidence for both conflict types."""

    root = SortedMismatchS3Root("ihv-cenic", "IHV/SORTED/BLOCKS")
    runtime = s3_transport.SortedMismatchRuntime(aws="aws", endpoint_url=None)
    source_key = f"{root.prefix}/H4/set/image.JPG"
    destination_key = f"{root.prefix}/H5/set/image.JPG"
    marker_key = f"{root.prefix}/H5/set/_SPLIT.txt"
    source = {"Key": source_key, "Size": 10, "ETag": '"source"'}
    copy_item = {
        "source": source,
        "source_key": source_key,
        "destination_key": destination_key,
    }
    plan = sorted_mismatch_contracts.SortedMismatchCorrectionPlan(
        copy_operations=[],
        generated_objects=[
            {
                "content": "relation: split\n",
                "content_type": "text/plain; charset=utf-8",
                "destination_key": marker_key,
                "relation_type": "split",
            }
        ],
        source_prefixes=[],
        destination_prefixes=[f"{root.prefix}/H5/set/"],
        kept_source_keys=[],
        planned_by_dest_key={destination_key: copy_item},
        source_delete_keys=[],
    )
    existing_objects = {
        destination_key: {"Key": destination_key, "Size": 9, "ETag": '"old"'},
        marker_key: {"Key": marker_key, "Size": 12, "ETag": '"marker"'},
    }
    calls: list[tuple[str, str, str]] = []

    def record_call(operation: str, source: str, destination: str) -> None:
        """Record transport evidence and fail at the requested operation."""

        calls.append((operation, source, destination))
        if failure_index == len(calls) - 1:
            raise RuntimeError("backup operation failed")

    monkeypatch.setattr(
        s3_verification,
        "destination_objects",
        lambda *_args: existing_objects,
    )
    monkeypatch.setattr(
        s3_transport,
        "copy_object",
        lambda source, destination, **_kwargs: record_call("copy", source, destination),
    )
    monkeypatch.setattr(
        s3_verification,
        "verify_key_matches",
        lambda source, destination, *_args: record_call(
            "verify", str(source["Key"]), destination
        ),
    )
    report: dict[str, Any] = {"backups": []}
    execution = sorted_mismatch_execution_context.SortedMismatchExecutionContext(
        root=root,
        runtime=runtime,
        backup_prefix=f"{root.prefix}/_backups/run",
        execute=execute,
        report=report,
    )

    if failure_index is None:
        repairs = sorted_mismatch_destination_preflight.prepare_destination_conflicts(
            plan, execution
        )
        assert repairs == [copy_item]
    else:
        with pytest.raises(RuntimeError, match="backup operation failed"):
            sorted_mismatch_destination_preflight.prepare_destination_conflicts(
                plan, execution
            )

    backup_keys = [
        f"{execution.backup_prefix}/size-conflict/{destination_key}",
        f"{execution.backup_prefix}/generated-marker-conflict/{marker_key}",
    ]
    expected_calls = [
        ("copy", destination_key, backup_keys[0]),
        ("verify", destination_key, backup_keys[0]),
        ("copy", marker_key, backup_keys[1]),
        ("verify", marker_key, backup_keys[1]),
    ]
    call_count = 0 if not execute else 4 if failure_index is None else failure_index + 1
    assert calls == expected_calls[:call_count]
    expected_backups = [
        {
            "action": "backup_size_conflict_destination",
            "key": destination_key,
            "backup_key": backup_keys[0],
            "status": "backed_up" if execute and failure_index not in (0, 1) else "dry_run",
        },
        {
            "action": "backup_generated_marker_destination",
            "key": marker_key,
            "backup_key": backup_keys[1],
            "status": "backed_up" if execute and failure_index is None else "dry_run",
        },
    ]
    assert report["backups"] == expected_backups[: 1 if failure_index in (0, 1) else 2]
