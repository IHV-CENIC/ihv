"""Tests for sorter previous-report reuse indexes."""

from __future__ import annotations

from scripts.ihv_sorter import set_reuse_index


def test_build_set_reuse_index_filters_records_and_indexes_inventory() -> None:
    """Keep only usable set records and normalize previous inventory paths."""
    previous_report = {
        "generated_at": "2026-06-02T01:00:00Z",
        "inventory": {
            "/M3M/DJI_001/DJI_0001.JPG": {
                "path": "/M3M/DJI_001/DJI_0001.JPG",
                "type": "file",
                "size": 10,
                "modified": "2026-06-02T00:00:00Z",
                "etag": None,
            },
        },
        "sets": [
            {"set": "/M3M/DJI_001/", "assigned_blocks": "A"},
            {"set": ""},
            {"assigned_blocks": "missing set"},
            "not a record",
        ],
    }

    index = set_reuse_index.build_set_reuse_index(previous_report)

    assert index.generated_at == "2026-06-02T01:00:00Z"
    assert list(index.records) == ["M3M/DJI_001"]
    assert index.records["M3M/DJI_001"]["assigned_blocks"] == "A"
    assert "M3M/DJI_001/DJI_0001.JPG" in index.inventory.entries


def test_build_set_reuse_index_handles_missing_previous_report() -> None:
    """Create an empty reuse index when no previous report payload is available."""
    index = set_reuse_index.build_set_reuse_index(None)

    assert index.generated_at is None
    assert index.records == {}
    assert index.inventory.entries == {}
