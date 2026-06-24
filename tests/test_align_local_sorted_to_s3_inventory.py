"""Tests for local sorted-storage inventory loading helpers."""

from __future__ import annotations

import json

from align_local_sorted_to_s3_test_support import ObjectEntry
from align_local_sorted_to_s3_inventory import (
    PrefixMove,
    list_s3_objects_command,
    load_prefix_moves_from_report,
    object_entries_from_s3_page,
    prefix_move_from_report_sync,
)


def test_s3_list_command_includes_optional_runtime_flags() -> None:
    command = list_s3_objects_command(
        "aws",
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS/",
        endpoint_url="https://s3.example.test",
        profile="field-backup",
        continuation_token="next-page",
    )

    assert command == [
        "aws",
        "--profile",
        "field-backup",
        "--endpoint-url",
        "https://s3.example.test",
        "s3api",
        "list-objects-v2",
        "--bucket",
        "ihv-cenic",
        "--prefix",
        "IHV_UPLOAD/_sorted_data/BLOCKS/",
        "--output",
        "json",
        "--continuation-token",
        "next-page",
    ]


def test_s3_page_parser_filters_non_file_and_hidden_entries() -> None:
    payload = {
        "Contents": [
            {"Key": "IHV_UPLOAD/_sorted_data/BLOCKS/", "Size": 0},
            {"Key": "IHV_UPLOAD/_sorted_data/BLOCKS/H2/image.jpg", "Size": 12},
            {"Key": "IHV_UPLOAD/_sorted_data/BLOCKS/H2/.DS_Store", "Size": 1},
            {"Key": "IHV_UPLOAD/_sorted_data/BLOCKS/H2/._image.jpg", "Size": 1},
            {"Key": "IHV_UPLOAD/other/H2/image.jpg", "Size": 12},
            "not-a-dict",
        ]
    }

    entries = object_entries_from_s3_page(
        payload,
        "IHV_UPLOAD/_sorted_data/BLOCKS/",
        include_hidden=False,
    )

    assert entries == [ObjectEntry("H2/image.jpg", 12)]


def test_prefix_move_from_report_sync_filters_non_moves() -> None:
    assert (
        prefix_move_from_report_sync(
            {
                "status": "skipped",
                "source_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H2/",
                "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H4/",
            },
            bucket="ihv-cenic",
            root_prefix="IHV_UPLOAD/_sorted_data/BLOCKS/",
        )
        is None
    )
    assert (
        prefix_move_from_report_sync(
            {
                "status": "synced",
                "source_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H2/",
                "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H2/",
            },
            bucket="ihv-cenic",
            root_prefix="IHV_UPLOAD/_sorted_data/BLOCKS/",
        )
        is None
    )


def test_prefix_move_from_report_sync_returns_relative_prefixes() -> None:
    prefix_move = prefix_move_from_report_sync(
        {
            "status": "synced",
            "source_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H2/old/",
            "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H4/new/",
        },
        bucket="ihv-cenic",
        root_prefix="IHV_UPLOAD/_sorted_data/BLOCKS/",
    )

    assert prefix_move == PrefixMove("H2/old", "H4/new")


def test_load_prefix_moves_from_report_deduplicates_synced_prefixes(tmp_path) -> None:
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps(
            {
                "syncs": [
                    {
                        "status": "synced",
                        "source_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
                            "Cd/2025-12-15/mini/images/"
                        ),
                        "destination_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
                            "Ce/2025-12-15/mini/images/"
                        ),
                    },
                    {
                        "status": "synced",
                        "source_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
                            "Cd/2025-12-15/mini/images/"
                        ),
                        "destination_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
                            "Ce/2025-12-15/mini/images/"
                        ),
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    prefix_moves = load_prefix_moves_from_report(
        report,
        bucket="ihv-cenic",
        root_prefix="IHV_UPLOAD/_sorted_data/BLOCKS/",
    )

    assert prefix_moves == [
        PrefixMove("Cd/2025-12-15/mini/images", "Ce/2025-12-15/mini/images")
    ]
