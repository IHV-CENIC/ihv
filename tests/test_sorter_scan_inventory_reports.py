"""Tests for sorter inventory report helpers."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from scripts.ihv_sorter.scan_inventory import build_local_inventory, normalize_inventory_entry
from scripts.ihv_sorter.scan_inventory_reports import (
    build_inventory_tree,
    describe_inventory_change,
    diff_inventory,
    inventory_counts,
    load_json_report,
)


def _entry(
    path: str,
    *,
    entry_type: str = "file",
    size: int | None = 10,
    modified: str | None = "2026-06-02T00:00:00Z",
    etag: str | None = None,
) -> dict[str, object]:
    """Build a normalized inventory entry for report-helper tests."""

    return normalize_inventory_entry(
        {
            "path": path,
            "type": entry_type,
            "size": size,
            "modified": modified,
            "etag": etag,
        }
    )


def test_inventory_counts_summarizes_entries_by_type() -> None:
    """Inventory summaries should count directories, files, and total entries."""

    inventory = {
        "M3M": _entry("M3M", entry_type="directory", size=None, modified=None),
        "M3M/DJI_0001.JPG": _entry("M3M/DJI_0001.JPG"),
    }

    assert inventory_counts(inventory) == {
        "entries": 2,
        "directories": 1,
        "files": 1,
    }


def test_build_local_inventory_owns_utc_mtime_normalization(tmp_path: Path) -> None:
    """Persist local file modification times as timezone-aware UTC values."""

    media_path = tmp_path / "I360" / "capture.insv"
    media_path.parent.mkdir()
    media_path.write_bytes(b"sample")
    os.utime(media_path, (0, 0))

    inventory = build_local_inventory(tmp_path)

    assert inventory["I360/capture.insv"]["modified"] == ("1970-01-01T00:00:00+00:00")


def test_build_inventory_tree_creates_virtual_directories_and_sorts_children() -> None:
    """Tree payloads should create missing parents and sort dirs before files."""

    inventory = {
        "z-file.txt": _entry("z-file.txt"),
        "M3M/DJI_0002.JPG": _entry("M3M/DJI_0002.JPG"),
        "M3M/DJI_0001.JPG": _entry("M3M/DJI_0001.JPG"),
    }

    tree = build_inventory_tree(inventory)

    assert [child["name"] for child in tree["children"]] == ["M3M", "z-file.txt"]
    [m3m_node] = [child for child in tree["children"] if child["name"] == "M3M"]
    assert [child["name"] for child in m3m_node["children"]] == [
        "DJI_0001.JPG",
        "DJI_0002.JPG",
    ]


def test_load_json_report_handles_missing_dict_and_invalid_payload(
    tmp_path: Path,
) -> None:
    """Previous report loading should accept objects and reject non-object JSON."""

    assert load_json_report(None) is None
    assert load_json_report(tmp_path / "missing.json") is None

    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps({"sets": []}), encoding="utf-8")
    assert load_json_report(report_path) == {"sets": []}

    invalid_path = tmp_path / "invalid.json"
    invalid_path.write_text(json.dumps([]), encoding="utf-8")
    with pytest.raises(RuntimeError, match="JSON report must be an object"):
        load_json_report(invalid_path)

    malformed_path = tmp_path / "malformed.json"
    malformed_path.write_text("{", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        load_json_report(malformed_path)


def test_diff_inventory_reports_added_changed_and_deleted_entries() -> None:
    """Inventory diffs should normalize previous rows and classify changes."""

    previous = {
        "old.txt": {"path": "old.txt", "type": "file", "size": 1},
        "changed.txt": {"path": "changed.txt", "type": "file", "size": 1},
    }
    current = {
        "new.txt": _entry("new.txt", size=2),
        "changed.txt": _entry("changed.txt", size=3),
    }

    changes = diff_inventory(previous, current)

    assert [item["path"] for item in changes["added"]] == ["new.txt"]
    assert [item["path"] for item in changes["changed"]] == ["changed.txt"]
    assert [item["path"] for item in changes["deleted"]] == ["old.txt"]
    assert describe_inventory_change(changes["changed"][0]).startswith("size: 1 -> 3")
