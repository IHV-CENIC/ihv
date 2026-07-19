"""Tests for sorter orchestration inventory preparation."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from scripts.ihv_sorter import orchestration_inventory


def test_prepare_sorter_inventory_builds_local_payloads(tmp_path: Path, monkeypatch) -> None:
    """Prepare local inventory, metadata, tree, and diff payloads through the owner module."""
    local_inventory = {"I360/file.insv": {"type": "file", "size": 10}}
    media_metadata = {"I360/file.insv": {"created_at": "2026-04-20T00:00:00Z"}}
    tree = {"I360": {"files": ["file.insv"]}}
    changes = {"added": [], "changed": [], "deleted": []}
    previous_report = {"inventory": {"old.insv": {"size": 1}}}

    def fake_build_local_inventory(
        root: Path,
        *,
        iso_utc_from_mtime,
    ) -> dict[str, dict[str, Any]]:
        assert root == tmp_path
        assert callable(iso_utc_from_mtime)
        return local_inventory

    def fake_build_s3_inventory(_s3ctx: object) -> dict[str, dict[str, Any]]:
        raise AssertionError("local inventory path should not build an S3 inventory")

    def fake_load_media_metadata_cache(
        previous: dict[str, Any] | None,
        inventory: dict[str, dict[str, Any]],
        s3ctx: object | None,
        *,
        s3_key_from_rel,
    ) -> dict[str, dict[str, Any]]:
        assert previous is previous_report
        assert inventory is local_inventory
        assert s3ctx is None
        assert callable(s3_key_from_rel)
        return media_metadata

    def fake_build_inventory_tree(
        inventory: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        assert inventory is local_inventory
        return tree

    def fake_diff_inventory(
        previous_inventory: dict[str, Any] | None,
        inventory: dict[str, dict[str, Any]],
    ) -> dict[str, list[dict[str, Any]]]:
        assert previous_inventory is previous_report["inventory"]
        assert inventory is local_inventory
        return changes

    monkeypatch.setattr(
        orchestration_inventory,
        "build_local_inventory",
        fake_build_local_inventory,
    )
    monkeypatch.setattr(
        orchestration_inventory,
        "build_s3_inventory",
        fake_build_s3_inventory,
    )
    monkeypatch.setattr(
        orchestration_inventory,
        "load_media_metadata_cache",
        fake_load_media_metadata_cache,
    )
    monkeypatch.setattr(
        orchestration_inventory,
        "build_inventory_tree",
        fake_build_inventory_tree,
    )
    monkeypatch.setattr(orchestration_inventory, "diff_inventory", fake_diff_inventory)

    assert orchestration_inventory.prepare_sorter_inventory(
        tmp_path,
        previous_report=previous_report,
        s3ctx=None,
    ) == (local_inventory, media_metadata, tree, changes)


def test_prepare_sorter_inventory_builds_s3_payloads(tmp_path: Path, monkeypatch) -> None:
    """Use S3 object metadata for inventory while preserving metadata-cache key resolution."""
    s3ctx = SimpleNamespace(prefix="IHV_UPLOAD")
    s3_inventory = {"M3M/file.mp4": {"type": "file", "size": 20}}
    media_metadata = {"M3M/file.mp4": {"created_at": "2026-04-21T00:00:00Z"}}
    tree = {"M3M": {"files": ["file.mp4"]}}
    changes = {"added": [{"path": "M3M/file.mp4"}], "changed": [], "deleted": []}

    def fake_build_local_inventory(
        _root: Path,
        *,
        iso_utc_from_mtime,
    ) -> dict[str, dict[str, Any]]:
        raise AssertionError("S3 inventory path should not build a local inventory")

    def fake_build_s3_inventory(s3_context: object) -> dict[str, dict[str, Any]]:
        assert s3_context is s3ctx
        return s3_inventory

    def fake_load_media_metadata_cache(
        previous: dict[str, Any] | None,
        inventory: dict[str, dict[str, Any]],
        s3_context: object | None,
        *,
        s3_key_from_rel,
    ) -> dict[str, dict[str, Any]]:
        assert previous is None
        assert inventory is s3_inventory
        assert s3_context is s3ctx
        assert s3_key_from_rel(s3ctx.prefix, "M3M/file.mp4") == "IHV_UPLOAD/M3M/file.mp4"
        return media_metadata

    def fake_build_inventory_tree(
        inventory: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        assert inventory is s3_inventory
        return tree

    def fake_diff_inventory(
        previous_inventory: dict[str, Any] | None,
        inventory: dict[str, dict[str, Any]],
    ) -> dict[str, list[dict[str, Any]]]:
        assert previous_inventory is None
        assert inventory is s3_inventory
        return changes

    monkeypatch.setattr(
        orchestration_inventory,
        "build_local_inventory",
        fake_build_local_inventory,
    )
    monkeypatch.setattr(
        orchestration_inventory,
        "build_s3_inventory",
        fake_build_s3_inventory,
    )
    monkeypatch.setattr(
        orchestration_inventory,
        "load_media_metadata_cache",
        fake_load_media_metadata_cache,
    )
    monkeypatch.setattr(
        orchestration_inventory,
        "build_inventory_tree",
        fake_build_inventory_tree,
    )
    monkeypatch.setattr(orchestration_inventory, "diff_inventory", fake_diff_inventory)

    assert orchestration_inventory.prepare_sorter_inventory(
        tmp_path,
        previous_report=None,
        s3ctx=s3ctx,
    ) == (s3_inventory, media_metadata, tree, changes)
