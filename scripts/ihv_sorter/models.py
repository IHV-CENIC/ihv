"""Shared dataclasses for the unsorted-media sorter helpers.

The dataclasses in this module define the core records exchanged between the sorter discovery,
assignment, reporting, and runtime layers.
"""

from __future__ import annotations

import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class FileAssignment:
    """Describe the block assignment for one media file."""

    file_name: str
    dominant_block: str
    point_count: int
    block_counts: Counter[str]
    point_blocks: list[str]
    inferred_from: str = ""
    nearest_block: str | None = None
    nearest_block_dist_m: float | None = None
    gps_point: tuple[float, float] | None = None


@dataclass
class MediaSet:
    """Group media files that are processed as one sorter set."""

    source: str
    mode: str
    set_path: Path
    media_files: list[Path]


@dataclass
class S3Context:
    """Carry S3-backed discovery state for a sorter run."""

    bucket: str
    prefix: str
    endpoint_url: str | None
    virtual_root: Path
    temp_root: Path
    keys: list[str]
    key_set: set[str]
    object_map: dict[str, dict[str, Any]]


@dataclass(frozen=True)
class SorterOutputPaths:
    """Hold the report paths emitted by the sorter."""

    report_text_path: Path
    json_report_path: Path
    progress_report_path: Path
    previous_json_path: Path | None


@dataclass
class SorterInputContext:
    """Describe the resolved input root and any temporary S3 state."""

    unsorted_root: Path
    s3_mode: bool
    s3ctx: S3Context | None
    temp_dir_ctx: tempfile.TemporaryDirectory[str] | None


@dataclass(frozen=True)
class ExiftoolRuntime:
    """Describe the exiftool executable selected for a run."""

    path: str | None
    enabled: bool
