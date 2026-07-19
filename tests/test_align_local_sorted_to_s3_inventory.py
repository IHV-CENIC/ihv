"""Tests for local sorted-storage inventory loading helpers."""

from __future__ import annotations

from align_local_sorted_to_s3_test_support import ObjectEntry
from storage.scripts.align_local_sorted_to_s3_inventory import (
    list_s3_objects_command,
    object_entries_from_s3_page,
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
