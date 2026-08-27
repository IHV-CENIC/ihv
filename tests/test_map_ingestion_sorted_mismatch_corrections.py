"""Sorted-media mismatch owner and S3 execution-safety regressions."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest
from map.ingestion import (
    sorted_mismatch_contracts,
    sorted_mismatch_destination_preflight,
    sorted_mismatch_execution,
    sorted_mismatch_execution_context,
    sorted_mismatch_generated_objects,
    sorted_mismatch_plan_builder,
    sorted_mismatch_plan_duplicate,
    sorted_mismatch_plan_split,
)
from map.ingestion import (
    sorted_mismatch_s3_transport as s3_transport,
    sorted_mismatch_s3_verification as s3_verification,
)
from map.ingestion.sorted_mismatch_contracts import (
    SortedMismatchS3Root,
)


def test_sorted_mismatch_planning_owners_are_direct_and_bounded() -> None:
    """Planning contracts, moves, and splits should have direct focused modules."""

    assert importlib.util.find_spec("map.ingestion.sorted_mismatch_plan") is None
    assert importlib.util.find_spec("map.ingestion.sorted_mismatch_s3") is None
    assert sorted_mismatch_contracts.__all__ == [
        "ObjectLister",
        "SortedMismatchCorrectionPlan",
        "SortedMismatchPlanState",
        "SortedMismatchS3Root",
        "record_planned_destination",
        "same_object",
        "same_size",
        "sorted_destination_prefix",
    ]
    assert sorted_mismatch_plan_builder.__all__ == ["build_sorted_mismatch_correction_plan"]
    assert sorted_mismatch_plan_duplicate.__all__ == [
        "add_duplicate_cleanup_plan",
        "inventory_sha256",
        "verify_duplicate_cleanup_plans",
    ]
    assert sorted_mismatch_plan_split.__all__ == ["add_split_candidate_plan"]
    assert sorted_mismatch_generated_objects.__all__ == ["record_generated_text_object"]
    assert sorted_mismatch_execution_context.__all__ == ["SortedMismatchExecutionContext"]
    assert sorted_mismatch_destination_preflight.__all__ == ["prepare_destination_conflicts"]
    assert sorted_mismatch_execution.__all__ == ["apply_sorted_mismatch_plan"]
    assert s3_transport.__all__ == [
        "SortedMismatchRuntime",
        "backup_prefix",
        "bucket_versioning_status",
        "copy_object",
        "delete_keys",
        "head_object",
        "list_objects",
        "parse_s3_root",
        "put_text_object",
        "runtime_from_request",
        "sync_prefix",
    ]
    assert s3_verification.__all__ == [
        "destination_objects",
        "mismatched_after_sync",
        "verify_all_destinations",
        "verify_key_matches",
        "verify_text_object",
    ]
    context_source = Path(sorted_mismatch_execution_context.__file__).read_text(
        encoding="utf-8"
    )
    preflight_source = Path(sorted_mismatch_destination_preflight.__file__).read_text(
        encoding="utf-8"
    )
    execution_source = Path(sorted_mismatch_execution.__file__).read_text(encoding="utf-8")
    builder_source = Path(sorted_mismatch_plan_builder.__file__).read_text(encoding="utf-8")
    split_source = Path(sorted_mismatch_plan_split.__file__).read_text(encoding="utf-8")
    generated_source = Path(sorted_mismatch_generated_objects.__file__).read_text(
        encoding="utf-8"
    )
    assert "class SortedMismatchExecutionContext" in context_source
    assert "class SortedMismatchExecution" not in execution_source
    assert "def prepare_destination_conflicts" in preflight_source
    assert "def _prepare_copy_conflicts" in preflight_source
    assert "def _prepare_copy_conflicts" not in execution_source
    assert "def _prepare_generated_object_conflicts" not in execution_source
    assert not hasattr(sorted_mismatch_execution, "SortedMismatchExecution")
    assert "class _SortedMismatchPlanState" not in builder_source
    assert "planned generated-object collision" not in split_source
    assert "planned generated-object collision" in generated_source
    for module in (
        sorted_mismatch_contracts,
        sorted_mismatch_destination_preflight,
        sorted_mismatch_execution_context,
        sorted_mismatch_generated_objects,
        sorted_mismatch_plan_builder,
        sorted_mismatch_plan_duplicate,
        sorted_mismatch_plan_split,
    ):
        for name in ("Callable", "dataclass", "json", "sorted_mismatch_plan"):
            assert name not in module.__dict__


def test_generated_text_object_owner_is_idempotent_and_collision_safe() -> None:
    """Deduplicate matching marker plans and reject conflicting payloads."""
    generated_objects: list[dict[str, str]] = []
    destination_key = "IHV/SORTED/BLOCKS/Ce/set/_COMBINED.txt"

    for _ in range(2):
        sorted_mismatch_generated_objects.record_generated_text_object(
            generated_objects,
            destination_key=destination_key,
            content="relation: combination\n",
            relation_type="combination",
        )

    assert generated_objects == [
        {
            "content": "relation: combination\n",
            "content_type": "text/plain; charset=utf-8",
            "destination_key": destination_key,
            "relation_type": "combination",
        }
    ]
    with pytest.raises(RuntimeError, match="planned generated-object collision"):
        sorted_mismatch_generated_objects.record_generated_text_object(
            generated_objects,
            destination_key=destination_key,
            content="different\n",
            relation_type="combination",
        )


def test_destination_preflight_backs_up_copy_and_marker_conflicts(
    monkeypatch: Any,
) -> None:
    """Preserve conflicting ordinary and generated destinations before execution."""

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
    monkeypatch.setattr(
        s3_verification,
        "destination_objects",
        lambda *_args: existing_objects,
    )
    monkeypatch.setattr(
        s3_transport,
        "copy_object",
        lambda source, destination, **_kwargs: calls.append(("copy", source, destination)),
    )
    monkeypatch.setattr(
        s3_verification,
        "verify_key_matches",
        lambda source, destination, *_args: calls.append(
            ("verify", str(source["Key"]), destination)
        ),
    )
    report: dict[str, Any] = {"backups": []}
    execution = sorted_mismatch_execution_context.SortedMismatchExecutionContext(
        root=root,
        runtime=runtime,
        backup_prefix=f"{root.prefix}/_backups/run",
        execute=True,
        report=report,
    )

    repairs = sorted_mismatch_destination_preflight.prepare_destination_conflicts(
        plan,
        execution,
    )

    assert repairs == [copy_item]
    assert [item["action"] for item in report["backups"]] == [
        "backup_size_conflict_destination",
        "backup_generated_marker_destination",
    ]
    assert [item["status"] for item in report["backups"]] == [
        "backed_up",
        "backed_up",
    ]
    assert [call[0] for call in calls] == ["copy", "verify", "copy", "verify"]


def test_sorted_mismatch_execution_verifies_before_deleting_sources(
    monkeypatch: Any,
) -> None:
    """Destructive execution should verify copies and markers before source deletion."""

    root = SortedMismatchS3Root("ihv-cenic", "IHV/SORTED/BLOCKS")
    runtime = s3_transport.SortedMismatchRuntime(aws="aws", endpoint_url=None)
    source_key = f"{root.prefix}/H4/set/image.JPG"
    destination_key = f"{root.prefix}/H5/set/image.JPG"
    source = {"Key": source_key, "Size": 10, "ETag": '"etag"'}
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
                "destination_key": f"{root.prefix}/H5/set/_SPLIT.txt",
                "relation_type": "split",
            }
        ],
        source_prefixes=[
            {
                "source": "H4/set",
                "source_prefix": f"{root.prefix}/H4/set/",
                "destination_prefix": f"{root.prefix}/H5/set/",
                "operation": "prefix_sync",
                "object_count": "1",
            }
        ],
        destination_prefixes=[f"{root.prefix}/H5/set/"],
        kept_source_keys=[],
        planned_by_dest_key={destination_key: copy_item},
        source_delete_keys=[source_key],
    )
    calls: list[str] = []
    monkeypatch.setattr(
        s3_verification,
        "destination_objects",
        lambda *_args: calls.append("list-destinations") or {},
    )
    monkeypatch.setattr(
        s3_transport,
        "sync_prefix",
        lambda *_args: calls.append("sync"),
    )
    monkeypatch.setattr(
        s3_verification,
        "mismatched_after_sync",
        lambda *_args, **_kwargs: calls.append("find-repairs") or [copy_item],
    )
    monkeypatch.setattr(
        s3_transport,
        "copy_object",
        lambda *_args, **_kwargs: calls.append("copy"),
    )
    monkeypatch.setattr(
        s3_verification,
        "verify_key_matches",
        lambda *_args: calls.append("verify-copy"),
    )
    monkeypatch.setattr(
        s3_verification,
        "verify_all_destinations",
        lambda *_args, **_kwargs: calls.append("verify-all"),
    )
    monkeypatch.setattr(
        s3_transport,
        "put_text_object",
        lambda *_args, **_kwargs: calls.append("write-marker"),
    )
    monkeypatch.setattr(
        s3_verification,
        "verify_text_object",
        lambda *_args, **_kwargs: calls.append("verify-marker"),
    )
    monkeypatch.setattr(
        s3_transport,
        "delete_keys",
        lambda *_args, **_kwargs: calls.append("delete-sources") or 1,
    )
    monkeypatch.setattr(
        s3_transport,
        "list_objects",
        lambda *_args: calls.append("check-sources") or [],
    )
    report = {
        key: [] for key in ("syncs", "backups", "copies", "generated_objects", "deletions")
    }

    remaining = sorted_mismatch_execution.apply_sorted_mismatch_plan(
        sorted_mismatch_execution_context.SortedMismatchExecutionContext(
            root=root,
            runtime=runtime,
            backup_prefix=f"{root.prefix}/_backups/run",
            execute=True,
            report=report,
        ),
        plan,
    )

    assert remaining == {"H4/set": 0}
    assert calls == [
        "list-destinations",
        "sync",
        "find-repairs",
        "copy",
        "verify-copy",
        "verify-all",
        "write-marker",
        "verify-marker",
        "delete-sources",
        "check-sources",
    ]
    assert report["deletions"] == [{"action": "delete_source_objects", "count": 1}]


def test_duplicate_retirement_requires_versioning_and_reverification(
    monkeypatch: Any,
) -> None:
    """Re-check both immutable inventories before version-deleting a duplicate prefix."""

    root = SortedMismatchS3Root("ihv-cenic", "IHV/SORTED/BLOCKS")
    runtime = s3_transport.SortedMismatchRuntime(aws="aws", endpoint_url=None)
    source_key = f"{root.prefix}/Cd/set/image.JPG"
    plan = sorted_mismatch_contracts.SortedMismatchCorrectionPlan(
        copy_operations=[],
        generated_objects=[],
        source_prefixes=[
            {
                "source": "Cd/set",
                "destination": "Ce/set",
                "source_prefix": f"{root.prefix}/Cd/set/",
                "destination_prefix": f"{root.prefix}/Ce/set/",
                "operation": "verified_duplicate_retirement",
                "object_count": "1",
            }
        ],
        destination_prefixes=[],
        kept_source_keys=[],
        planned_by_dest_key={},
        source_delete_keys=[source_key],
    )
    calls: list[str] = []
    monkeypatch.setattr(
        s3_transport,
        "bucket_versioning_status",
        lambda *_args: calls.append("versioning") or "Enabled",
    )
    monkeypatch.setattr(
        sorted_mismatch_destination_preflight,
        "prepare_destination_conflicts",
        lambda *_args: [],
    )
    monkeypatch.setattr(s3_verification, "mismatched_after_sync", lambda *_a, **_k: [])
    monkeypatch.setattr(s3_verification, "verify_all_destinations", lambda *_a, **_k: None)
    monkeypatch.setattr(
        sorted_mismatch_execution,
        "_verify_duplicate_cleanup_plans",
        lambda *_args, **_kwargs: calls.append("reverify") or 1,
    )
    monkeypatch.setattr(
        s3_transport,
        "delete_keys",
        lambda *_args, **_kwargs: calls.append("delete") or 1,
    )
    monkeypatch.setattr(s3_transport, "list_objects", lambda *_args: [])
    report = {
        key: [] for key in ("syncs", "backups", "copies", "generated_objects", "deletions")
    }

    remaining = sorted_mismatch_execution.apply_sorted_mismatch_plan(
        sorted_mismatch_execution_context.SortedMismatchExecutionContext(
            root=root,
            runtime=runtime,
            backup_prefix=f"{root.prefix}/_backups/run",
            execute=True,
            report=report,
        ),
        plan,
    )

    assert remaining == {"Cd/set": 0}
    assert calls == ["versioning", "reverify", "delete"]
    assert report["syncs"] == [
        {
            "source_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/Cd/set/",
            "destination_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/Ce/set/",
            "status": "synced",
            "operation": "verified_duplicate_retirement",
        }
    ]


def test_duplicate_retirement_fails_closed_without_versioning(monkeypatch: Any) -> None:
    """Do not start duplicate cleanup when source deletion would not be recoverable."""

    root = SortedMismatchS3Root("ihv-cenic", "IHV/SORTED/BLOCKS")
    plan = sorted_mismatch_contracts.SortedMismatchCorrectionPlan(
        copy_operations=[],
        generated_objects=[],
        source_prefixes=[{"operation": "verified_duplicate_retirement"}],
        destination_prefixes=[],
        kept_source_keys=[],
        planned_by_dest_key={},
        source_delete_keys=[f"{root.prefix}/Cd/set/image.JPG"],
    )
    monkeypatch.setattr(s3_transport, "bucket_versioning_status", lambda *_args: "")

    with pytest.raises(RuntimeError, match="requires S3 bucket versioning"):
        sorted_mismatch_execution.apply_sorted_mismatch_plan(
            sorted_mismatch_execution_context.SortedMismatchExecutionContext(
                root=root,
                runtime=s3_transport.SortedMismatchRuntime("aws", None),
                backup_prefix=f"{root.prefix}/_backups/run",
                execute=True,
                report={"syncs": []},
            ),
            plan,
        )


def test_sorted_mismatch_s3_helpers_parse_root_and_share_listing(
    monkeypatch: Any,
) -> None:
    """S3 helper ownership should preserve root parsing and listing runtime policy."""

    root = s3_transport.parse_s3_root("s3://ihv-cenic/IHV/SORTED/BLOCKS/")
    runtime = s3_transport.SortedMismatchRuntime(
        aws="aws",
        endpoint_url="https://s3-west.nrp-nautilus.io",
    )
    captured: dict[str, object] = {}

    def fake_list_s3_objects(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
        **kwargs: object,
    ) -> list[dict[str, object]]:
        captured.update(
            bucket=bucket,
            prefix=prefix,
            endpoint_url=endpoint_url,
            **kwargs,
        )
        return [
            {"Key": f"{root.prefix}/H5/file-a.JPG", "Size": 10},
            {"Key": f"{root.prefix}/H5/file-b.JPG", "Size": 20},
        ]

    monkeypatch.setattr(
        s3_transport._s3_cli,
        "list_s3_objects",
        fake_list_s3_objects,
    )

    objects = s3_transport.list_objects(f"{root.prefix}/H5/", root, runtime)

    assert root == SortedMismatchS3Root(
        bucket="ihv-cenic",
        prefix="IHV/SORTED/BLOCKS",
    )
    assert [item["Key"] for item in objects] == [
        f"{root.prefix}/H5/file-a.JPG",
        f"{root.prefix}/H5/file-b.JPG",
    ]
    assert captured == {
        "bucket": "ihv-cenic",
        "prefix": f"{root.prefix}/H5/",
        "endpoint_url": "https://s3-west.nrp-nautilus.io",
        "executable": "aws",
        "global_options": (
            "--cli-connect-timeout",
            "60",
            "--cli-read-timeout",
            "300",
        ),
    }
    transport_source = Path(s3_transport.__file__).read_text(encoding="utf-8")
    assert '"list-objects-v2"' not in transport_source
    assert "NextContinuationToken" not in transport_source
    assert s3_transport.backup_prefix(root, "", "2026-06-24T12:34:56Z") == (
        "IHV/SORTED/_correction_backups/sorted-media-tag-mismatches-20260624T123456Z"
    )


def test_sorted_mismatch_root_parser_keeps_operation_specific_errors() -> None:
    """Correction input should preserve its root-URI error contract after sharing parsing."""

    with pytest.raises(ValueError, match="root_uri must be an S3 URI"):
        s3_transport.parse_s3_root("bucket/IHV/SORTED/BLOCKS")
    with pytest.raises(ValueError, match="root_uri is missing bucket"):
        s3_transport.parse_s3_root("s3:///IHV/SORTED/BLOCKS")
