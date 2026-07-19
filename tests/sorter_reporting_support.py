"""Shared helpers for the split sorter reporting regression modules."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Sequence

from scripts.ihv_sorter.models import FileAssignment, MediaSet
from scripts.ihv_sorter.set_date_resolution import SetDateInfo


def build_media_set(
    root: Path,
    *,
    source: str,
    file_names: Sequence[str],
    set_name: str = "set1",
    mode: str = "folder-set",
) -> MediaSet:
    """Build one media-set test fixture rooted under the requested source directory."""
    set_path = root / source / set_name
    set_path.mkdir(parents=True)
    return MediaSet(
        source=source,
        mode=mode,
        set_path=set_path,
        media_files=[set_path / file_name for file_name in file_names],
    )


def minimal_date_info() -> SetDateInfo:
    """Build the smallest valid set-created record for report tests."""
    return SetDateInfo(
        created_date="2026-04-25",
        resolved_via="",
        metadata_date=None,
        metadata_source=None,
        metadata_file=None,
        filename_date=None,
        filename_source=None,
        filename_file=None,
        last_modified_date=None,
        last_modified_source=None,
        last_modified_file=None,
        discrepancy_note=None,
    )


def minimal_m3m_assignment() -> FileAssignment:
    """Build a minimal M3M assignment record with no resolved GPS block."""
    return FileAssignment(
        file_name="DJI_0001.JPG",
        dominant_block="UNKNOWN",
        point_count=0,
        block_counts=Counter(),
        point_blocks=[],
    )


def minimal_set_record(**overrides: object) -> dict[str, object]:
    """Build the smallest report-record payload needed for line-rendering tests."""
    base: dict[str, object] = {
        "set": "M3M/DJI_001",
        "set_date": "2026-04-25",
        "set_created": {},
        "assigned_blocks": "UNKNOWN",
        "primary_block": "UNKNOWN",
        "files_analyzed": 1,
        "routing_note": "",
        "nearest_unknown_block": None,
        "destination": "IHV_BLOCKS/UNKNOWN/2026-04-25/M3M/DJI_001",
        "filename_chunks": [],
        "gps_seam": None,
    }
    base.update(overrides)
    return base


def m3m_assignment_with_gps(
    file_name: str,
    lon: float,
    lat: float,
    block: str = "G",
) -> FileAssignment:
    """Build a minimal M3M assignment record that includes one GPS point."""
    return FileAssignment(
        file_name=file_name,
        dominant_block=block,
        point_count=1,
        block_counts=Counter({block: 1}),
        point_blocks=[block],
        gps_point=(lon, lat),
    )
