"""Tests for approved sorted-media mismatch correction planning."""

from __future__ import annotations

import csv
import importlib.util
import json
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
    sorted_mismatch_plan_split,
)
from map.ingestion import (
    sorted_mismatch_s3_transport as s3_transport,
    sorted_mismatch_s3_verification as s3_verification,
)
from map.ingestion.sorted_mismatch_contracts import (
    SortedMismatchS3Root,
)
from map.ingestion.sorted_mismatch_corrections import (
    SortedMismatchCorrectionRequest,
    apply_sorted_mismatch_corrections,
)
from map.ingestion.sorted_mismatch_plan_builder import (
    build_sorted_mismatch_correction_plan,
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
    assert sorted_mismatch_plan_split.__all__ == ["add_split_candidate_plan"]
    assert sorted_mismatch_generated_objects.__all__ == ["record_generated_text_object"]
    assert sorted_mismatch_execution_context.__all__ == ["SortedMismatchExecutionContext"]
    assert sorted_mismatch_destination_preflight.__all__ == ["prepare_destination_conflicts"]
    assert sorted_mismatch_execution.__all__ == ["apply_sorted_mismatch_plan"]
    assert s3_transport.__all__ == [
        "SortedMismatchRuntime",
        "backup_prefix",
        "copy_object",
        "delete_keys",
        "head_object",
        "list_objects",
        "parse_s3_root",
        "put_text_object",
        "run_aws",
        "run_aws_json",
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


def test_sorted_mismatch_s3_helpers_parse_root_and_page_objects(
    monkeypatch: Any,
) -> None:
    """S3 helper ownership should preserve root parsing and paginated listing."""

    root = s3_transport.parse_s3_root("s3://ihv-cenic/IHV/SORTED/BLOCKS/")
    runtime = s3_transport.SortedMismatchRuntime(
        aws="aws",
        endpoint_url="https://s3-west.nrp-nautilus.io",
    )
    calls: list[tuple[str, ...]] = []

    def fake_run_aws_json(
        seen_runtime: s3_transport.SortedMismatchRuntime,
        *args: str,
    ) -> dict[str, object]:
        assert seen_runtime == runtime
        calls.append(args)
        if "--continuation-token" in args:
            return {
                "Contents": [{"Key": f"{root.prefix}/H5/file-b.JPG", "Size": 20}],
                "IsTruncated": False,
            }
        return {
            "Contents": [{"Key": f"{root.prefix}/H5/file-a.JPG", "Size": 10}],
            "IsTruncated": True,
            "NextContinuationToken": "token-2",
        }

    monkeypatch.setattr(s3_transport, "run_aws_json", fake_run_aws_json)

    objects = s3_transport.list_objects(f"{root.prefix}/H5/", root, runtime)

    assert root == SortedMismatchS3Root(
        bucket="ihv-cenic",
        prefix="IHV/SORTED/BLOCKS",
    )
    assert [item["Key"] for item in objects] == [
        f"{root.prefix}/H5/file-a.JPG",
        f"{root.prefix}/H5/file-b.JPG",
    ]
    assert "--continuation-token" in calls[1]
    assert s3_transport.backup_prefix(root, "", "2026-06-24T12:34:56Z") == (
        "IHV/SORTED/_correction_backups/sorted-media-tag-mismatches-20260624T123456Z"
    )


def test_sorted_mismatch_root_parser_keeps_operation_specific_errors() -> None:
    """Correction input should preserve its root-URI error contract after sharing parsing."""

    with pytest.raises(ValueError, match="root_uri must be an S3 URI"):
        s3_transport.parse_s3_root("bucket/IHV/SORTED/BLOCKS")
    with pytest.raises(ValueError, match="root_uri is missing bucket"):
        s3_transport.parse_s3_root("s3:///IHV/SORTED/BLOCKS")


def test_build_sorted_mismatch_correction_plan_maps_spatial_rows() -> None:
    """Spatial mismatch rows should become prefix sync and object copy plans."""

    root = SortedMismatchS3Root(
        bucket="ihv-cenic",
        prefix="IHV/SORTED/BLOCKS",
    )
    source_prefix = f"{root.prefix}/H4/2026-03-25/m3m/"
    source_objects = [
        {"Key": f"{source_prefix}image.JPG", "Size": 30, "ETag": '"etag-image"'},
        {"Key": f"{source_prefix}DJI_001.MRK", "Size": 10, "ETag": '"etag-sidecar"'},
    ]

    def list_objects(prefix: str, plan_root: SortedMismatchS3Root) -> list[dict[str, Any]]:
        assert plan_root == root
        return source_objects if prefix == source_prefix else []

    plan = build_sorted_mismatch_correction_plan(
        [
            {
                "relative_set_path": "H4/2026-03-25/m3m",
                "path_block": "H4",
                "gps_suggested_block": "H5",
                "finding_category": "spatial_discrepancy",
            }
        ],
        root,
        list_objects,
    )

    assert plan.source_prefixes == [
        {
            "source": "H4/2026-03-25/m3m",
            "destination": "H5/2026-03-25/m3m",
            "source_prefix": source_prefix,
            "destination_prefix": f"{root.prefix}/H5/2026-03-25/m3m/",
            "operation": "prefix_sync",
            "object_count": "2",
            "total_size": "40",
        }
    ]
    assert plan.destination_prefixes == [f"{root.prefix}/H5/2026-03-25/m3m/"]
    assert plan.source_delete_keys == sorted(item["Key"] for item in source_objects)
    assert sorted(plan.planned_by_dest_key) == [
        f"{root.prefix}/H5/2026-03-25/m3m/DJI_001.MRK",
        f"{root.prefix}/H5/2026-03-25/m3m/image.JPG",
    ]
    assert plan.copy_operations == []


def test_sorted_mismatch_non_block_destinations_are_siblings_of_blocks() -> None:
    """OFFICE and CREEK corrections must leave the vineyard BLOCKS hierarchy."""

    root = SortedMismatchS3Root(
        bucket="ihv-cenic",
        prefix="IHV/SORTED/BLOCKS",
    )

    assert (
        sorted_mismatch_contracts.sorted_destination_prefix(
            root,
            "OFFICE",
            "2026-06-08/mini/DJI_001",
        )
        == "IHV/SORTED/OFFICE/2026-06-08/mini/DJI_001/"
    )
    assert (
        sorted_mismatch_contracts.sorted_destination_prefix(
            root,
            "creek",
            "2026-06-08/mini/DJI_002",
        )
        == "IHV/SORTED/CREEK/2026-06-08/mini/DJI_002/"
    )
    assert (
        sorted_mismatch_contracts.sorted_destination_prefix(
            root,
            "H4",
            "2026-06-08/mini/DJI_003",
        )
        == "IHV/SORTED/BLOCKS/H4/2026-06-08/mini/DJI_003/"
    )


@pytest.mark.parametrize("destination", ["CREEK", "OFFICE"])
def test_build_sorted_mismatch_plan_routes_non_block_destination_outside_blocks(
    destination: str,
) -> None:
    """An approved non-block row should produce an outside-BLOCKS prefix sync."""

    root = SortedMismatchS3Root(
        bucket="ihv-cenic",
        prefix="IHV/SORTED/BLOCKS",
    )
    source_prefix = f"{root.prefix}/H4/2026-06-08/mini/DJI_001/"
    source = {
        "Key": f"{source_prefix}video.MP4",
        "Size": 30,
        "ETag": '"etag-video"',
    }

    plan = build_sorted_mismatch_correction_plan(
        [
            {
                "relative_set_path": "H4/2026-06-08/mini/DJI_001",
                "path_block": "H4",
                "gps_suggested_block": destination,
                "finding_category": "spatial_discrepancy",
            }
        ],
        root,
        lambda prefix, _root: [source] if prefix == source_prefix else [],
    )

    assert plan.source_prefixes[0]["destination_prefix"] == (
        f"IHV/SORTED/{destination}/2026-06-08/mini/DJI_001/"
    )
    assert list(plan.planned_by_dest_key) == [
        f"IHV/SORTED/{destination}/2026-06-08/mini/DJI_001/video.MP4"
    ]


def test_apply_sorted_mismatch_corrections_plans_split_candidate(
    monkeypatch: Any,
    tmp_path: Path,
) -> None:
    """Split candidates should copy media by block and duplicate sidecars."""

    source_set = "H4/2026-03-25/m3m/DJI_001"
    root_prefix = "IHV/SORTED/BLOCKS"
    media_h4 = f"{root_prefix}/{source_set}/DJI_20260325150238_0001_D.JPG"
    media_h5 = f"{root_prefix}/{source_set}/DJI_20260325150239_0002_D.JPG"
    sidecar = f"{root_prefix}/{source_set}/DJI_001.MRK"
    source_objects = [
        {"Key": media_h4, "Size": 30, "ETag": '"etag-h4"'},
        {"Key": media_h5, "Size": 31, "ETag": '"etag-h5"'},
        {"Key": sidecar, "Size": 10, "ETag": '"etag-sidecar"'},
    ]

    def fake_list_objects(
        prefix: str,
        root: object,
        runtime: object,
    ) -> list[dict[str, object]]:
        if prefix == f"{root_prefix}/{source_set}/":
            return source_objects
        return []

    monkeypatch.setattr(s3_transport, "list_objects", fake_list_objects)
    csv_path = tmp_path / "sorted-media-tag-mismatches.csv"
    output_path = tmp_path / "apply-report.json"
    _write_rows(
        csv_path,
        [
            {
                "relative_set_path": source_set,
                "path_block": "H4",
                "gps_suggested_block": "",
                "finding_category": "split_candidate",
                "split_candidate_plan_json": json.dumps(
                    {
                        "action": "split_block",
                        "relative_set_path": source_set,
                        "status": "ready",
                        "blocks": [
                            {
                                "block_id": "H4",
                                "media_relative_paths": [
                                    f"{source_set}/DJI_20260325150238_0001_D.JPG"
                                ],
                                "sidecar_relative_paths": [f"{source_set}/DJI_001.MRK"],
                                "lineage_marker_files": [
                                    {
                                        "content": "relation: split\nsource: H4\n",
                                        "file_name": "_SPLIT SET - from set H4__DJI_001_.txt",
                                        "relation_type": "split",
                                    }
                                ],
                            },
                            {
                                "block_id": "H5",
                                "media_relative_paths": [
                                    f"{source_set}/DJI_20260325150239_0002_D.JPG"
                                ],
                                "sidecar_relative_paths": [f"{source_set}/DJI_001.MRK"],
                                "lineage_marker_files": [
                                    {
                                        "content": "relation: split\nsource: H4\n",
                                        "file_name": "_SPLIT SET - from set H4__DJI_001_.txt",
                                        "relation_type": "split",
                                    }
                                ],
                            },
                        ],
                    }
                ),
            }
        ],
    )

    report = apply_sorted_mismatch_corrections(
        SortedMismatchCorrectionRequest(
            mismatch_csv_path=csv_path,
            output_report_path=output_path,
            root_uri=f"s3://ihv-cenic/{root_prefix}/",
        )
    )

    source = report["source_prefixes"][0]
    assert source["operation"] == "object_split"
    assert source["planned_destination_count"] == "4"
    assert source["planned_delete_count"] == "1"
    assert report["syncs"] == []
    assert report["summary"]["planned_destination_objects"] == 4
    assert report["summary"]["planned_object_copies"] == 2
    assert report["summary"]["planned_generated_objects"] == 2
    assert report["summary"]["remaining_source_objects"] == {source_set: 3}


def test_combination_relation_rows_plan_plaintext_markers_without_media_moves(
    monkeypatch: Any,
    tmp_path: Path,
) -> None:
    """Reviewed combo rows should create only generated lineage-marker work."""

    relative_path = "Ce/2025-12-16/m3m/DJI_006"
    csv_path = tmp_path / "sorted-media-set-relations.csv"
    output_path = tmp_path / "apply-report.json"
    marker = {
        "content": "relation: combination\ncontinues_set: Ce/2025/DJI_005\n",
        "file_name": "_COMBINED SET - continues Ce__2025__DJI_005_.txt",
        "relation_type": "combination",
        "relative_set_path": relative_path,
    }
    monkeypatch.setattr(s3_transport, "list_objects", lambda *_args: [])
    _write_rows(
        csv_path,
        [
            {
                "relative_set_path": relative_path,
                "relation_type": "combination",
                "review_action": "write_lineage_marker",
                "marker_plan_json": json.dumps(marker),
            }
        ],
    )

    report = apply_sorted_mismatch_corrections(
        SortedMismatchCorrectionRequest(
            mismatch_csv_path=csv_path,
            output_report_path=output_path,
            root_uri="s3://ihv-cenic/IHV/SORTED/BLOCKS/",
        )
    )

    assert report["source_prefixes"] == []
    assert report["summary"]["planned_destination_objects"] == 0
    assert report["summary"]["planned_object_copies"] == 0
    assert report["summary"]["planned_generated_objects"] == 1
    assert report["summary"]["remaining_source_objects"] == {}


def _write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = sorted({key for row in rows for key in row})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
