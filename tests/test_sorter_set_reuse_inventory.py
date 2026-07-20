"""Tests for sorter set-reuse inventory fingerprints."""

from __future__ import annotations

from pathlib import Path

from scripts.ihv_sorter import set_reuse_inventory
from scripts.ihv_sorter.models import MediaSet


def _entry(path: str, *, size: int = 10, modified: str = "2026-06-02T00:00:00Z"):
    """Build a minimal inventory entry."""

    return {
        "path": path,
        "type": "file",
        "size": size,
        "modified": modified,
        "etag": None,
    }


def test_relevant_inventory_paths_include_file_sidecars_and_lrv_proxy(
    tmp_path: Path,
) -> None:
    """File sets should fingerprint media, GPS sidecars, and INSV LRV proxies."""

    unsorted_root = tmp_path / "unsorted"
    media_rel = "I360/Camera01/VID_20260602_120000_00_001.insv"
    sidecar_rel = "I360/Camera01/VID_20260602_120000_00_001.srt"
    proxy_rel = "I360/Camera01/LRV_20260602_120000_01_001.lrv"
    inventory = {
        media_rel: _entry(media_rel, size=100),
        sidecar_rel: _entry(sidecar_rel, size=5),
        proxy_rel: _entry(proxy_rel, size=50),
        "I360/Camera01/unrelated.srt": _entry("I360/Camera01/unrelated.srt", size=1),
    }
    media_set = MediaSet(
        source="I360",
        mode="i360-video-set",
        set_path=unsorted_root / media_rel,
        media_files=[unsorted_root / media_rel],
    )

    paths = set_reuse_inventory.relevant_inventory_paths(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=set_reuse_inventory.build_inventory_path_index(inventory),
    )

    assert paths == [proxy_rel, media_rel, sidecar_rel]


def test_relevant_inventory_paths_exclude_legacy_proxy_for_segmented_insv(
    tmp_path: Path,
) -> None:
    """Fingerprint only the canonical capture-level LRV proxy for segmented INSV media."""
    unsorted_root = tmp_path / "unsorted"
    media_rel = "I360/Camera01/VID_20260602_120000_00_001-004.insv"
    proxy_rel = "I360/Camera01/LRV_20260602_120000_01_001.lrv"
    legacy_proxy_rel = "I360/Camera01/LRV_20260602_120000_01_001-004.lrv"
    inventory = {
        media_rel: _entry(media_rel, size=100),
        proxy_rel: _entry(proxy_rel, size=50),
        legacy_proxy_rel: _entry(legacy_proxy_rel, size=50),
    }
    media_set = MediaSet(
        source="I360",
        mode="i360-video-set",
        set_path=unsorted_root / media_rel,
        media_files=[unsorted_root / media_rel],
    )

    paths = set_reuse_inventory.relevant_inventory_paths(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=set_reuse_inventory.build_inventory_path_index(inventory),
    )

    assert paths == [proxy_rel, media_rel]


def test_folder_set_fingerprint_uses_descendant_inventory(tmp_path: Path) -> None:
    """Folder-set fingerprints should include the set directory and descendants."""

    unsorted_root = tmp_path / "unsorted"
    set_rel = "M3M/DJI_001"
    image_rel = f"{set_rel}/DJI_0001.JPG"
    sidecar_rel = f"{set_rel}/flight.srt"
    inventory = {
        set_rel: {"path": set_rel, "type": "directory", "size": None},
        image_rel: _entry(image_rel),
        sidecar_rel: _entry(sidecar_rel, size=5),
    }
    media_set = MediaSet(
        source="M3M",
        mode="folder-set",
        set_path=unsorted_root / set_rel,
        media_files=[unsorted_root / image_rel],
    )

    fingerprint = set_reuse_inventory.set_inventory_fingerprint(
        media_set,
        unsorted_root=unsorted_root,
        inventory_index=set_reuse_inventory.build_inventory_path_index(inventory),
    )

    assert fingerprint is not None
    assert [entry["path"] for entry in fingerprint["entries"]] == [
        set_rel,
        image_rel,
        sidecar_rel,
    ]
