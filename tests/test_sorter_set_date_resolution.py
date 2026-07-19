"""Regression tests for sorter set-date resolution helpers."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from scripts.ihv_sorter.set_date_cache import (
    MediaCacheDetails,
)
from scripts.ihv_sorter.set_date_candidate_collection import (
    collect_set_date_candidates,
)
from scripts.ihv_sorter.set_date_candidates import (
    SetDateCandidate,
    infer_filename_date_for_path,
)
from scripts.ihv_sorter.set_date_metadata_resolution import (
    load_media_metadata_cache,
    record_created_date_resolution,
    resolve_metadata_date_candidate,
)


class _S3Context:
    """Minimal S3 context for cache-key tests."""

    def __init__(self, prefix: str) -> None:
        """Initialize with the given S3 prefix."""
        self.prefix = prefix


def test_load_media_metadata_cache_filters_to_current_inventory() -> None:
    """Keep only cache entries that still map to current inventory files."""
    s3ctx = _S3Context("IHV_UPLOAD/_unsorted")
    previous_report = {
        "media_metadata": {
            "IHV_UPLOAD/_unsorted/set/file.jpg#etag-1": {"metadata_date": "2026-05-01"},
            "IHV_UPLOAD/_unsorted/set/stale.jpg#etag-2": {"metadata_date": "2026-05-02"},
            "IHV_UPLOAD/_unsorted/set/empty.jpg#etag-3": {},
        }
    }
    current_inventory = {
        "set/file.jpg": {"type": "file", "etag": "etag-1"},
        "set/folder": {"type": "dir", "etag": "etag-folder"},
        "set/empty.jpg": {"type": "file", "etag": "etag-3"},
    }

    filtered = load_media_metadata_cache(
        previous_report,
        current_inventory,
        s3ctx,
        s3_key_from_rel=lambda prefix, rel_posix: f"{prefix}/{rel_posix}",
    )

    assert filtered == {
        "IHV_UPLOAD/_unsorted/set/file.jpg#etag-1": {"metadata_date": "2026-05-01"}
    }


def test_resolve_metadata_date_candidate_uses_cached_metadata_first() -> None:
    """Reuse a cached metadata date without forcing a live media analysis pass."""
    media_file = Path("set/file.jpg")

    candidate, metadata_from_cache = resolve_metadata_date_candidate(
        [media_file],
        unsorted_root=Path("unused"),
        inventory={},
        media_metadata={},
        media_details={
            media_file: MediaCacheDetails(
                rel_posix="set/file.jpg",
                inventory_entry={},
                cache_entry={
                    "metadata_date": "2026-05-01",
                    "metadata_source": "DateTimeOriginal",
                },
            )
        },
        filename_candidate=None,
        last_modified_candidate=None,
        s3ctx=None,
        use_exiftool=False,
        exiftool_cmd="exiftool",
    )

    assert candidate == SetDateCandidate(
        date=dt.date(2026, 5, 1),
        media_file=media_file,
        source="DateTimeOriginal",
    )
    assert metadata_from_cache is True


def test_infer_filename_date_for_path_falls_back_to_parent_directory() -> None:
    """Use the nearest dated path fragment when the filename itself has no capture date."""
    media_file = Path("M3M/DJI_202603251450_001/IMG_0001.JPG")

    parsed, source_text = infer_filename_date_for_path(media_file)

    assert parsed == dt.date(2026, 3, 25)
    assert source_text == "DJI_202603251450_001"


def test_collect_set_date_candidates_updates_cache_and_returns_sources(
    tmp_path: Path,
) -> None:
    """Seed cache metadata and return filename plus LastModified candidates per file."""
    unsorted_root = tmp_path / "unsorted"
    media_file = unsorted_root / "set" / "DJI_20260325150238_0001_D.JPG"
    media_metadata: dict[str, dict[str, object]] = {}

    filename_candidates, last_modified_candidates, media_details = collect_set_date_candidates(
        [media_file],
        unsorted_root=unsorted_root,
        inventory={
            "set/DJI_20260325150238_0001_D.JPG": {
                "etag": "etag-1",
                "modified": "2026-03-26T02:04:45+00:00",
            }
        },
        media_metadata=media_metadata,
        s3ctx=_S3Context("IHV_UPLOAD/_unsorted"),
        s3_key_from_rel=lambda prefix, rel_posix: f"{prefix}/{rel_posix}",
    )

    assert filename_candidates == [
        SetDateCandidate(
            date=dt.date(2026, 3, 25),
            media_file=media_file,
            source="DJI_20260325150238_0001_D.JPG",
        )
    ]
    assert last_modified_candidates == [
        SetDateCandidate(
            date=dt.date(2026, 3, 26),
            media_file=media_file,
            source="S3 LastModified",
        )
    ]
    cache_entry = media_details[media_file].cache_entry
    assert cache_entry is not None
    assert cache_entry["s3_key"] == "IHV_UPLOAD/_unsorted/set/DJI_20260325150238_0001_D.JPG"
    assert cache_entry["filename_date"] == "2026-03-25"
    assert cache_entry["last_modified_date"] == "2026-03-26"
    assert isinstance(cache_entry.get("updated_at"), str)


def test_record_created_date_resolution_updates_selected_cache_entry() -> None:
    """Persist the chosen created-date fields back into the selected cache entry."""
    media_file = Path("set/file.jpg")
    cache_entry: dict[str, object] = {}

    record_created_date_resolution(
        {
            media_file: MediaCacheDetails(
                rel_posix="set/file.jpg",
                inventory_entry={},
                cache_entry=cache_entry,
            )
        },
        created_file=media_file,
        created_date=dt.date(2026, 5, 30),
        resolved_via="filename",
    )

    assert cache_entry["created_date"] == "2026-05-30"
    assert cache_entry["resolved_via"] == "filename"
    assert isinstance(cache_entry.get("updated_at"), str)
