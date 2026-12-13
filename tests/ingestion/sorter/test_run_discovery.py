"""Tests for the media-set discovery step of one sorter run."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from ingestion.sorter import sort_unsorted_media_by_block as run
from ingestion.sorter.models import MediaSet


def test_discover_sorter_media_sets_uses_local_discovery_with_sources(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Normalize source args and dispatch filesystem runs to local discovery."""
    discovered = [
        MediaSet(
            source="I360",
            mode="i360-video-set",
            set_path=tmp_path / "I360" / "file.insv",
            media_files=[tmp_path / "I360" / "file.insv"],
        )
    ]
    calls: list[tuple[Path, int, set[str]]] = []

    def fake_discover_local_media_sets(
        unsorted_root: Path,
        *,
        max_sets: int,
        include_sources: set[str],
    ) -> list[MediaSet]:
        calls.append((unsorted_root, max_sets, include_sources))
        return discovered

    monkeypatch.setattr(
        run,
        "discover_local_media_sets",
        fake_discover_local_media_sets,
    )

    result = run.discover_sorter_media_sets(
        tmp_path,
        max_sets=-5,
        source_args=["i360", "m3m"],
        s3ctx=None,
    )

    assert result is discovered
    assert calls == [(tmp_path, 0, {"i360", "m3m"})]


def test_discover_sorter_media_sets_uses_s3_discovery(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Normalize source args and dispatch S3 runs to S3 discovery."""
    s3ctx = SimpleNamespace(bucket="bucket", prefix="prefix")
    discovered = [
        MediaSet(
            source="M3M",
            mode="folder-set",
            set_path=tmp_path / "M3M" / "set",
            media_files=[tmp_path / "M3M" / "set" / "file.jpg"],
        )
    ]
    calls: list[tuple[object, int, set[str]]] = []

    def fake_discover_s3_media_sets(
        s3_context: object,
        *,
        max_sets: int,
        include_sources: set[str],
    ) -> list[MediaSet]:
        calls.append((s3_context, max_sets, include_sources))
        return discovered

    monkeypatch.setattr(
        run,
        "discover_s3_media_sets",
        fake_discover_s3_media_sets,
    )

    result = run.discover_sorter_media_sets(
        tmp_path,
        max_sets=3,
        source_args=[],
        s3ctx=s3ctx,
    )

    assert result is discovered
    assert calls == [(s3ctx, 3, {"i360", "m3m", "mini"})]
