"""Tests for DJI capture-key ownership and Mini grouping semantics."""

from __future__ import annotations

from pathlib import Path

from scripts.ihv_sorter.dji_capture_keys import dji_capture_key, groupable_dji_capture_key


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_dji_capture_key_normalizes_timestamp_index_prefix() -> None:
    """Return the normalized capture key from DJI media and sidecar names."""

    assert dji_capture_key("DJI_20260325150238_0001_D_point0.SRT") == "DJI_20260325150238_0001"
    assert dji_capture_key("dji_20260325150238_0001.lrf") == "DJI_20260325150238_0001"
    assert dji_capture_key("DJI_20260325150238.MP4") == "DJI_20260325150238"


def test_dji_capture_key_rejects_non_dji_prefix() -> None:
    """Return an empty key for non-DJI capture names."""

    assert dji_capture_key("VID_20260325150238_0001.MP4") == ""
    assert dji_capture_key("CLIP0001.MP4") == ""


def test_groupable_dji_capture_key_requires_supported_mini_suffix() -> None:
    """Only supported Mini media and sidecar suffixes define timestamp groups."""

    assert (
        groupable_dji_capture_key("Mini/DJI_20260325150238_0001_D.JPG")
        == "DJI_20260325150238_0001"
    )
    assert (
        groupable_dji_capture_key("Mini/DJI_20260325150238_0001_D.SRT")
        == "DJI_20260325150238_0001"
    )
    assert groupable_dji_capture_key("Mini/DJI_20260325150238_0001_D.THM") == ""
    assert groupable_dji_capture_key("Mini/CLIP0001.MP4") == ""


def test_map_intake_uses_the_sorter_owner_without_a_compatibility_module() -> None:
    """Keep map intake on the direct sorter owner without restoring a map shim."""

    assert not (REPO_ROOT / "map" / "ingestion" / "dji_capture_keys.py").exists()
    map_source = (REPO_ROOT / "map" / "ingestion" / "unsorted_intake_grouping.py").read_text(
        encoding="utf-8"
    )
    sorter_source = (
        REPO_ROOT / "scripts" / "ihv_sorter" / "scan_discovery_sources.py"
    ).read_text(encoding="utf-8")

    assert "from scripts.ihv_sorter.dji_capture_keys import" in map_source
    assert "map.ingestion.dji_capture_keys" not in map_source
    assert "from scripts.ihv_sorter.dji_capture_keys import" in sorter_source
    assert "map.ingestion.dji_capture_keys" not in sorter_source
