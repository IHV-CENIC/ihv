"""Tests for sorted split-candidate action plan construction."""

from __future__ import annotations

from map.ingestion.sorted_split_candidate_plan import build_split_candidate_plan


def test_build_split_candidate_plan_assigns_media_and_duplicates_sidecars() -> None:
    """Split plans should map section evidence to media and copy sidecars to each block."""

    set_record = {"relative_set_path": "H4/2026-03-25/m3m/DJI_001"}
    media_a = f"{set_record['relative_set_path']}/DJI_20260325150238_0001_D.JPG"
    media_b = f"{set_record['relative_set_path']}/DJI_20260325150239_0002_D.JPG"
    sidecar = f"{set_record['relative_set_path']}/DJI_001.MRK"
    files = [
        {
            "key": f"IHV_UPLOAD/_sorted_data/BLOCKS/{media_a}",
            "relative_path": media_a,
            "role": "media",
            "filename_metadata": {
                "date_token": "20260325",
                "time_token": "150238",
                "point_index": 1,
            },
        },
        {
            "key": f"IHV_UPLOAD/_sorted_data/BLOCKS/{media_b}",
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
            "paired_media_keys": [f"IHV_UPLOAD/_sorted_data/BLOCKS/{media_b}"],
        },
    ]

    plan = build_split_candidate_plan(
        set_record,
        {
            "candidate": True,
            "blocks": ["H5", "H4"],
            "sections": [
                {"block_id": "H4", "start_index": 0, "end_index": 0},
                {"block_id": "H5", "relative_paths": [sidecar]},
            ],
        },
        files,
    )

    assert plan == {
        "action": "split_block",
        "blocks": [
            {
                "block_id": "H4",
                "media_relative_paths": [media_a],
                "sidecar_relative_paths": [sidecar],
            },
            {
                "block_id": "H5",
                "media_relative_paths": [media_b],
                "sidecar_relative_paths": [sidecar],
            },
        ],
        "relative_set_path": "H4/2026-03-25/m3m/DJI_001",
        "shared_media_relative_paths": [],
        "status": "ready",
    }
