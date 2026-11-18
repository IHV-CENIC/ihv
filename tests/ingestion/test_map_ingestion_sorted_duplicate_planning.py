"""Reviewed duplicate-retirement evidence and inventory verification regressions."""

from __future__ import annotations

import json
from typing import Any

import pytest

from ingestion.sorting.sorted_mismatch_contracts import SortedMismatchS3Root
from ingestion.sorting.sorted_mismatch_plan_builder import (
    build_sorted_mismatch_correction_plan,
)
from ingestion.sorting.sorted_mismatch_plan_duplicate import (
    verify_duplicate_cleanup_plans,
)


def _inventory_sha256(objects: list[dict[str, Any]], prefix: str) -> str:
    """Return the production suffix-and-size inventory digest for fixtures."""

    from ingestion.sorting.sorted_mismatch_plan_duplicate import inventory_sha256

    return inventory_sha256(objects, prefix)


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

    source_digest = _inventory_sha256(source_objects, source_prefix)
    destination_digest = _inventory_sha256(destination_objects, destination_prefix)
    assert plan.source_prefixes == [
        {
            "source": source_path,
            "destination": destination_path,
            "source_prefix": source_prefix,
            "destination_prefix": destination_prefix,
            "operation": "verified_duplicate_retirement",
            "object_count": "2",
            "total_size": "80",
            "inventory_sha256": source_digest,
            "source_object_count": "2",
            "source_total_size": "80",
            "source_inventory_sha256": source_digest,
            "destination_object_count": "2",
            "destination_total_size": "100",
            "destination_inventory_sha256": destination_digest,
            "direct_source_object_count": "1",
            "direct_destination_object_count": "1",
            "direct_size_exception_count": "0",
            "allowed_destination_size_differences_json": "[]",
        }
    ]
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

    destination_objects[1]["Size"] = 71
    with pytest.raises(
        ValueError, match="destination inventory changed after duplicate review"
    ):
        verify_duplicate_cleanup_plans(
            plan.source_prefixes,
            root=root,
            list_objects=list_objects,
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
