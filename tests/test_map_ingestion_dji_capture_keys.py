"""Tests for shared DJI capture filename key parsing."""

from __future__ import annotations

from map.ingestion.dji_capture_keys import dji_capture_key, groupable_dji_capture_key


def test_dji_capture_key_normalizes_timestamp_index_prefix() -> None:
    """Return the normalized capture key from DJI media and sidecar names."""
    assert (
        dji_capture_key("DJI_20260325150238_0001_D_point0.SRT")
        == "DJI_20260325150238_0001"
    )
    assert dji_capture_key("dji_20260325150238_0001.lrf") == (
        "DJI_20260325150238_0001"
    )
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
