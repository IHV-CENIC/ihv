"""Structured payload helpers for unsorted-media sorter set reports."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from scripts.ihv_sorter.block_hit_summaries import UNKNOWN_BLOCK
from scripts.ihv_sorter.models import MediaSet
from scripts.ihv_sorter.set_date_resolution import SetDateInfo

GPS_ASSIGNMENT_REPORT_VERSION = 3


def empty_set_created_record() -> dict[str, Any]:
    """Build the default nested ``set_created`` payload for set report records."""
    return {
        "date": "",
        "resolved_via": "",
        "metadata_date": "",
        "metadata_source": "",
        "metadata_file": "",
        "filename_date": "",
        "filename_source": "",
        "filename_file": "",
        "last_modified_date": "",
        "last_modified_source": "",
        "last_modified_file": "",
        "discrepancy_note": "",
    }


def build_set_created_record(set_date_info: SetDateInfo) -> dict[str, Any]:
    """Build the resolved nested ``set_created`` payload for one set."""
    return {
        "date": set_date_info.created_date,
        "resolved_via": set_date_info.resolved_via,
        "metadata_date": set_date_info.metadata_date,
        "metadata_source": set_date_info.metadata_source,
        "metadata_file": set_date_info.metadata_file,
        "filename_date": set_date_info.filename_date,
        "filename_source": set_date_info.filename_source,
        "filename_file": set_date_info.filename_file,
        "last_modified_date": set_date_info.last_modified_date,
        "last_modified_source": set_date_info.last_modified_source,
        "last_modified_file": set_date_info.last_modified_file,
        "discrepancy_note": set_date_info.discrepancy_note,
    }


def build_base_set_report_record(unsorted_root: Path, media_set: MediaSet) -> dict[str, Any]:
    """Build the shared default shape for success and failure set reports."""
    set_rel = media_set.set_path.relative_to(unsorted_root).as_posix()
    return {
        "set": set_rel,
        "source": media_set.source,
        "mode": media_set.mode,
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "assigned_blocks": UNKNOWN_BLOCK,
        "primary_block": UNKNOWN_BLOCK,
        "files_analyzed": 0,
        "set_date": "",
        "set_created": empty_set_created_record(),
        "destination": "",
        "routing_note": "",
        "gps_seam": None,
        "filename_chunks": [],
        "assignment_stats": {
            "direct_assignments": 0,
            "inferred_assignments": 0,
            "unknown_assignments": 0,
        },
        "inferred_assignments": 0,
        "nearest_unknown_block": None,
        "gps_assignment_version": GPS_ASSIGNMENT_REPORT_VERSION,
    }
