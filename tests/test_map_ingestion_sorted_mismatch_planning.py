"""Sorted-media mismatch destination, split, and marker planning regressions."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from map.ingestion import sorted_mismatch_contracts
from map.ingestion import sorted_mismatch_s3_transport as s3_transport
from map.ingestion.sorted_mismatch_contracts import SortedMismatchS3Root
from map.ingestion.sorted_mismatch_corrections import (
    SortedMismatchCorrectionRequest,
    apply_sorted_mismatch_corrections,
)
from map.ingestion.sorted_mismatch_plan_builder import (
    build_sorted_mismatch_correction_plan,
)
from map.ingestion.sorted_mismatch_plan_duplicate import (
    verify_duplicate_cleanup_plans,
)


def _inventory_sha256(objects: list[dict[str, Any]], prefix: str) -> str:
    """Return the production suffix-and-size inventory digest for fixtures."""

    from map.ingestion.sorted_mismatch_plan_duplicate import inventory_sha256

    return inventory_sha256(objects, prefix)


def test_build_sorted_mismatch_correction_plan_maps_spatial_rows() -> None:
    """Map spatial mismatch rows to prefix-sync and object-copy plans."""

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


def test_duplicate_cleanup_retires_only_reviewed_source_inventory() -> None:
    """Retire a wrong-block duplicate after direct media match despite derived differences."""

    root = SortedMismatchS3Root("ihv-cenic", "IHV/SORTED/BLOCKS")
    source_path = "Cd/2025/set"
    destination_path = "Ce/2025/set"
    source_prefix = f"{root.prefix}/{source_path}/"
    destination_prefix = f"{root.prefix}/{destination_path}/"
    source_objects = [
        {"Key": f"{source_prefix}image.JPG", "Size": 30, "ETag": '"source"'},
        {"Key": f"{source_prefix}derivatives/odm/log.json", "Size": 50},
    ]
    destination_objects = [
        {"Key": f"{destination_prefix}image.JPG", "Size": 30, "ETag": '"retained"'},
        {"Key": f"{destination_prefix}derivatives/odm/log.json", "Size": 70},
    ]

    def list_objects(prefix: str, _root: SortedMismatchS3Root) -> list[dict[str, Any]]:
        return source_objects if prefix == source_prefix else destination_objects

    plan = build_sorted_mismatch_correction_plan(
        [
            {
                "relation_type": "duplicate_cleanup",
                "review_action": "delete_duplicate_source",
                "relative_set_path": source_path,
                "retained_relative_set_path": destination_path,
                "source_object_count": str(len(source_objects)),
                "source_total_size": "80",
                "source_inventory_sha256": _inventory_sha256(
                    source_objects,
                    source_prefix,
                ),
                "destination_object_count": str(len(destination_objects)),
                "destination_total_size": "100",
                "destination_inventory_sha256": _inventory_sha256(
                    destination_objects,
                    destination_prefix,
                ),
                "allowed_destination_size_differences_json": "[]",
            }
        ],
        root,
        list_objects,
    )

    assert plan.source_prefixes[0]["operation"] == "verified_duplicate_retirement"
    assert plan.source_prefixes[0]["direct_source_object_count"] == "1"
    assert plan.source_prefixes[0]["direct_size_exception_count"] == "0"
    assert plan.source_delete_keys == sorted(item["Key"] for item in source_objects)
    assert plan.planned_by_dest_key == {}
    assert (
        verify_duplicate_cleanup_plans(
            plan.source_prefixes,
            root=root,
            list_objects=list_objects,
        )
        == 1
    )


def test_duplicate_cleanup_accepts_explicit_decoded_frame_prefix_exception() -> None:
    """Allow one reviewed video-size difference when the retained capture has extra frames."""

    root = SortedMismatchS3Root("ihv-cenic", "IHV/SORTED/BLOCKS")
    source_path = "OFFICE/2025/set"
    destination_path = "P/2025/set"
    source_prefix = f"{root.prefix}/{source_path}/"
    destination_prefix = f"{root.prefix}/{destination_path}/"
    relative_video = "capture.MP4"
    source_objects = [{"Key": f"{source_prefix}{relative_video}", "Size": 120}]
    destination_objects = [
        {"Key": f"{destination_prefix}{relative_video}", "Size": 110},
        {"Key": f"{destination_prefix}.capture.MP4.trinf", "Size": 5},
    ]
    exception = {
        "relative_path": relative_video,
        "source_size": 120,
        "destination_size": 110,
        "proof_type": "decoded_frame_prefix",
        "source_frame_count": 300,
        "destination_frame_count": 321,
        "source_sha256": "a" * 64,
        "destination_sha256": "b" * 64,
    }

    plan = build_sorted_mismatch_correction_plan(
        [
            {
                "relation_type": "duplicate_cleanup",
                "review_action": "delete_duplicate_source",
                "relative_set_path": source_path,
                "retained_relative_set_path": destination_path,
                "source_object_count": "1",
                "source_total_size": "120",
                "source_inventory_sha256": _inventory_sha256(
                    source_objects,
                    source_prefix,
                ),
                "destination_object_count": "2",
                "destination_total_size": "115",
                "destination_inventory_sha256": _inventory_sha256(
                    destination_objects,
                    destination_prefix,
                ),
                "allowed_destination_size_differences_json": json.dumps([exception]),
            }
        ],
        root,
        lambda prefix, _root: (
            source_objects if prefix == source_prefix else destination_objects
        ),
    )

    assert plan.source_prefixes[0]["direct_size_exception_count"] == "1"


def test_duplicate_cleanup_rejects_inventory_changed_after_review() -> None:
    """Require exact reviewed counts, bytes, and inventory digest before planning deletes."""

    root = SortedMismatchS3Root("ihv-cenic", "IHV/SORTED/BLOCKS")
    with pytest.raises(ValueError, match="source inventory changed after duplicate review"):
        build_sorted_mismatch_correction_plan(
            [
                {
                    "relation_type": "duplicate_cleanup",
                    "review_action": "delete_duplicate_source",
                    "relative_set_path": "Cd/2025/set",
                    "retained_relative_set_path": "Ce/2025/set",
                    "source_object_count": "2",
                    "source_total_size": "30",
                    "source_inventory_sha256": "a" * 64,
                    "destination_object_count": "1",
                    "destination_total_size": "30",
                    "destination_inventory_sha256": "b" * 64,
                    "allowed_destination_size_differences_json": "[]",
                }
            ],
            root,
            lambda *_args: [{"Key": "IHV/SORTED/BLOCKS/Cd/2025/set/image.JPG", "Size": 30}],
        )


def test_sorted_mismatch_non_block_destinations_are_siblings_of_blocks() -> None:
    """Place OFFICE and CREEK corrections beside the vineyard BLOCKS hierarchy."""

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
    """Produce an outside-BLOCKS prefix sync for an approved non-block row."""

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
    """Plan media by block and duplicate sidecars for a split candidate."""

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
    """Plan only generated lineage-marker work for reviewed combination rows."""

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


def test_apply_report_preserves_completed_prefix_history(
    monkeypatch: Any,
    tmp_path: Path,
) -> None:
    """Keep prior corrections in the stable ledger across later review batches and dry runs."""

    relative_path = "Ce/2025/DJI_006"
    csv_path = tmp_path / "relations.csv"
    output_path = tmp_path / "apply-report.json"
    prior_sync = {
        "source_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/Cd/old/",
        "destination_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/Ce/old/",
        "status": "synced",
    }
    output_path.write_text(
        json.dumps({"status": "success", "execute": False, "syncs": [prior_sync]}),
        encoding="utf-8",
    )
    _write_rows(
        csv_path,
        [
            {
                "relative_set_path": relative_path,
                "relation_type": "combination",
                "review_action": "write_lineage_marker",
                "marker_plan_json": json.dumps(
                    {
                        "content": "relation: combination\n",
                        "file_name": "_COMBINED SET - continues Ce__DJI_005_.txt",
                        "relation_type": "combination",
                        "relative_set_path": relative_path,
                    }
                ),
            }
        ],
    )
    monkeypatch.setattr(s3_transport, "list_objects", lambda *_args: [])

    report = apply_sorted_mismatch_corrections(
        SortedMismatchCorrectionRequest(
            mismatch_csv_path=csv_path,
            output_report_path=output_path,
        )
    )

    assert report["syncs"] == [prior_sync]
    assert report["summary"]["previous_sync_count"] == 1
    assert report["summary"]["new_sync_count"] == 0


def _write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    """Write stable CSV fixtures for dry-run correction planning."""

    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = sorted({key for row in rows for key in row})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
