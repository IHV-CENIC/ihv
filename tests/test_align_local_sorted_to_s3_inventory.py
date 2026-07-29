"""Tests for local sorted-storage inventory loading helpers."""

from __future__ import annotations

from align_local_sorted_to_s3_test_support import ObjectEntry
from storage.scripts.align_local_sorted_to_s3_inventory import (
    DEFAULT_S3_ROOT,
    list_local_entries,
    list_s3_objects_command,
    object_entries_from_s3_page,
    resolve_sorted_root,
)


def test_sorted_root_resolver_uses_the_sibling_canonical_directory(tmp_path) -> None:
    """The backup planner keeps canonical sorted media outside the raw upload tree."""

    upload_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED"
    blocks_root = sorted_root / "BLOCKS"
    creek_root = sorted_root / "CREEK"
    upload_root.mkdir()
    blocks_root.mkdir(parents=True)
    creek_root.mkdir()

    assert DEFAULT_S3_ROOT == "s3://ihv-cenic/IHV/SORTED/"
    assert resolve_sorted_root(upload_root) == sorted_root
    assert resolve_sorted_root(sorted_root) == sorted_root
    assert resolve_sorted_root(blocks_root) == sorted_root
    assert resolve_sorted_root(creek_root) == sorted_root


def test_local_inventory_includes_block_and_non_block_sorted_folders(tmp_path) -> None:
    """CREEK and OFFICE are peers of BLOCKS in the canonical local inventory."""

    sorted_root = tmp_path / "IHV/SORTED"
    for relative_path in (
        "BLOCKS/H4/set/image.jpg",
        "CREEK/set/creek.jpg",
        "OFFICE/set/office.jpg",
    ):
        path = sorted_root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"image")

    assert sorted(entry.relative_path for entry in list_local_entries(sorted_root)) == [
        "BLOCKS/H4/set/image.jpg",
        "CREEK/set/creek.jpg",
        "OFFICE/set/office.jpg",
    ]


def test_s3_list_command_includes_optional_runtime_flags() -> None:
    command = list_s3_objects_command(
        "aws",
        "ihv-cenic",
        "IHV/SORTED/BLOCKS/",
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
        "IHV/SORTED/BLOCKS/",
        "--output",
        "json",
        "--continuation-token",
        "next-page",
    ]


def test_s3_page_parser_filters_non_file_and_hidden_entries() -> None:
    payload = {
        "Contents": [
            {"Key": "IHV/SORTED/BLOCKS/", "Size": 0},
            {"Key": "IHV/SORTED/BLOCKS/H2/image.jpg", "Size": 12},
            {"Key": "IHV/SORTED/BLOCKS/H2/.DS_Store", "Size": 1},
            {"Key": "IHV/SORTED/BLOCKS/H2/._image.jpg", "Size": 1},
            {"Key": "IHV_UPLOAD/other/H2/image.jpg", "Size": 12},
            "not-a-dict",
        ]
    }

    entries = object_entries_from_s3_page(payload, "IHV/SORTED/BLOCKS/")

    assert entries == [ObjectEntry("H2/image.jpg", 12)]
