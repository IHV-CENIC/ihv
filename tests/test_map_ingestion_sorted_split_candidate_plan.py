"""Tests for sorted split-candidate action plan construction."""

from __future__ import annotations

from map.ingestion import sorted_split_candidate_plan, sorted_split_media_assignment
from map.ingestion.sorted_split_candidate_plan import build_split_candidate_plan
from map.ingestion.sorted_split_media_assignment import (
    SplitMediaAssignment,
    assign_split_media,
)


def test_split_media_assignment_is_the_direct_assignment_owner() -> None:
    """Keep file inventory, grouping, and section resolution out of plan assembly."""

    media_a = "H4/flight/DJI_20260325150238_0001_D.JPG"
    media_b = "H5/flight/DJI_20260325150239_0002_D.JPG"
    unassigned = "H5/flight/DJI_20260325150240_0003_D.JPG"
    sidecar = "flight/DJI_001.MRK"
    files = [
        {
            "key": f"IHV/SORTED/BLOCKS/{media_a}",
            "relative_path": media_a,
            "role": "media",
            "filename_metadata": {
                "date_token": "20260325",
                "time_token": "150238",
                "point_index": 1,
            },
        },
        {
            "key": f"IHV/SORTED/BLOCKS/{media_b}",
            "relative_path": media_b,
            "role": "media",
            "filename_metadata": {
                "date_token": "20260325",
                "time_token": "150239",
                "point_index": 2,
            },
        },
        {
            "relative_path": unassigned,
            "role": "media",
            "filename_metadata": {
                "date_token": "20260325",
                "time_token": "150240",
                "point_index": 3,
            },
        },
        {
            "relative_path": sidecar,
            "role": "sidecar",
            "paired_media_keys": [f"IHV/SORTED/BLOCKS/{media_b}"],
        },
    ]

    assignment = assign_split_media(
        ["H4", "H5", "H6"],
        [
            {"block_id": "H4", "start_index": 0, "end_index": 0},
            {"block_id": "H5", "relative_paths": [sidecar]},
        ],
        files,
    )

    assert assignment == SplitMediaAssignment(
        media_paths=(media_a, media_b, unassigned),
        sidecar_paths=(sidecar,),
        assigned_by_block={"H4": (media_a,), "H5": (media_b,), "H6": ()},
        unassigned_media_paths=(unassigned,),
        ambiguous_media_paths=(),
        empty_blocks=("H6",),
    )
    assert sorted_split_media_assignment.__all__ == [
        "SplitMediaAssignment",
        "assign_split_media",
    ]
    assert sorted_split_candidate_plan.__all__ == ["build_split_candidate_plan"]
    assert sorted_split_candidate_plan._assign_split_media is assign_split_media
    for moved_name in (
        "_files_by_relative_path",
        "_media_paths_for_section_indexes",
        "_ordered_media_groups",
        "_paths_for_role",
        "_section_media_paths",
    ):
        assert moved_name not in sorted_split_candidate_plan.__dict__


def test_build_split_candidate_plan_assigns_media_and_duplicates_sidecars() -> None:
    """Split plans should map section evidence to media and copy sidecars to each block."""

    set_record = {"relative_set_path": "H4/2026-03-25/m3m/DJI_001"}
    media_a = f"{set_record['relative_set_path']}/DJI_20260325150238_0001_D.JPG"
    media_b = f"{set_record['relative_set_path']}/DJI_20260325150239_0002_D.JPG"
    sidecar = f"{set_record['relative_set_path']}/DJI_001.MRK"
    files = [
        {
            "key": f"IHV/SORTED/BLOCKS/{media_a}",
            "relative_path": media_a,
            "role": "media",
            "filename_metadata": {
                "date_token": "20260325",
                "time_token": "150238",
                "point_index": 1,
            },
        },
        {
            "key": f"IHV/SORTED/BLOCKS/{media_b}",
            "relative_path": media_b,
            "role": "media",
            "filename_metadata": {
                "date_token": "20260325",
                "time_token": "150239",
                "point_index": 2,
            },
        },
        {
            "relative_path": sidecar,
            "role": "sidecar",
            "paired_media_keys": [f"IHV/SORTED/BLOCKS/{media_b}"],
        },
    ]

    plan = build_split_candidate_plan(
        set_record,
        {
            "candidate": True,
            "blocks": ["H5", "H4"],
            "sections": [
                {
                    "block_id": "H4",
                    "start_index": 0,
                    "end_index": 0,
                    "route_footprint": {"target_boundary_contained": True},
                },
                {
                    "block_id": "H5",
                    "relative_paths": [sidecar],
                    "route_footprint": {"target_boundary_contained": True},
                },
            ],
        },
        files,
    )

    assert plan["action"] == "split_block"
    assert plan["status"] == "ready"
    assert plan["relative_set_path"] == "H4/2026-03-25/m3m/DJI_001"
    assert plan["unassigned_media_relative_paths"] == []
    assert plan["ambiguous_media_relative_paths"] == []
    assert [item["media_relative_paths"] for item in plan["blocks"]] == [
        [media_a],
        [media_b],
    ]
    assert all(item["sidecar_relative_paths"] == [sidecar] for item in plan["blocks"])
    assert all(item["route_footprint_verified"] for item in plan["blocks"])
    markers = [item["lineage_marker_files"][0] for item in plan["blocks"]]
    assert all(marker["relation_type"] == "split" for marker in markers)
    assert all("H4__2026-03-25__m3m__DJI_001" in marker["file_name"] for marker in markers)


def test_split_plan_never_duplicates_unassigned_media_between_children() -> None:
    """Unresolved media must block a split instead of becoming shared child media."""

    parent = "H4/2026-03-25/m3m/DJI_001"
    assigned = f"{parent}/assigned.JPG"
    unresolved = f"{parent}/unresolved.JPG"

    plan = build_split_candidate_plan(
        {"relative_set_path": parent},
        {
            "candidate": True,
            "blocks": ["H4", "H5"],
            "sections": [
                {
                    "block_id": "H4",
                    "relative_paths": [assigned],
                    "route_footprint": {"target_boundary_contained": True},
                },
                {
                    "block_id": "H5",
                    "relative_paths": [],
                    "route_footprint": {"target_boundary_contained": True},
                },
            ],
        },
        [
            {"relative_path": assigned, "role": "media", "filename_metadata": {}},
            {"relative_path": unresolved, "role": "media", "filename_metadata": {}},
        ],
    )

    assert plan["status"] == "unassigned_media_files"
    assert plan["unassigned_media_relative_paths"] == [unresolved]
    assert plan["shared_media_relative_paths"] == []
    assert all(
        unresolved not in block_plan["media_relative_paths"] for block_plan in plan["blocks"]
    )
