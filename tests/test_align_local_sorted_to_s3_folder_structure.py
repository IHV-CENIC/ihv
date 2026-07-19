"""Tests for captured folder-structure parsing used by local alignment."""

from __future__ import annotations

from storage.scripts.align_local_sorted_to_s3_folder_structure import (
    list_folder_structure_entries,
    parse_folder_structure_line,
)
from align_local_sorted_to_s3_test_support import ObjectEntry


def test_parse_folder_structure_line_returns_depth_and_name() -> None:
    """Visual tree prefixes become stable depth/name pairs."""

    assert parse_folder_structure_line(".") == (0, ".")
    assert parse_folder_structure_line("| |____DJI_0001.JPG") == (2, "DJI_0001.JPG")
    assert parse_folder_structure_line("not tree output") is None


def test_list_folder_structure_entries_filters_hidden_files(tmp_path) -> None:
    """Captured folder structures produce file entries without ignored helper files."""

    folder_structure = tmp_path / "folder_structure.txt"
    folder_structure.write_text(
        "\n".join(
            [
                ".",
                "|____Cd",
                "| |____2025-12-15",
                "| | |____mini",
                "| | | |____images",
                "| | | | |____DJI_0001.JPG",
                "|____.DS_Store",
                "|____._DJI_0001.JPG",
            ]
        ),
        encoding="utf-8",
    )

    entries = list_folder_structure_entries(folder_structure, include_hidden=False)

    assert entries == [ObjectEntry("Cd/2025-12-15/mini/images/DJI_0001.JPG", 0)]


def test_list_folder_structure_entries_can_include_hidden_files(tmp_path) -> None:
    """The include-hidden flag keeps macOS helper files for audit-only plans."""

    folder_structure = tmp_path / "folder_structure.txt"
    folder_structure.write_text(
        "\n".join(
            [
                ".",
                "|____.DS_Store",
                "|____._DJI_0001.JPG",
            ]
        ),
        encoding="utf-8",
    )

    entries = list_folder_structure_entries(folder_structure, include_hidden=True)

    assert entries == [
        ObjectEntry(".DS_Store", 0),
        ObjectEntry("._DJI_0001.JPG", 0),
    ]
