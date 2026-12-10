"""Tests for the local sorted-storage inventory."""

from __future__ import annotations

from storage.scripts.align_local_sorted_to_s3_inventory import ObjectEntry, list_local_entries


def test_local_inventory_includes_block_and_non_block_sorted_folders(tmp_path) -> None:
    """CREEK and OFFICE are peers of BLOCKS, and ignored system files stay out."""

    sorted_root = tmp_path / "IHV/SORTED"
    for relative_path in (
        "BLOCKS/H4/set/image.jpg",
        "BLOCKS/H4/set/.DS_Store",
        "CREEK/set/creek.jpg",
        "OFFICE/set/office.jpg",
    ):
        path = sorted_root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"image")

    assert sorted(list_local_entries(sorted_root), key=lambda entry: entry.relative_path) == [
        ObjectEntry("BLOCKS/H4/set/image.jpg"),
        ObjectEntry("CREEK/set/creek.jpg"),
        ObjectEntry("OFFICE/set/office.jpg"),
    ]
