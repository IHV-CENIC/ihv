"""Shared dataclasses for the unsorted-media sorter helpers.

The dataclasses in this module define the core records exchanged between the sorter discovery,
assignment, reporting, and runtime layers.
"""

from __future__ import annotations

import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class FileAssignment:
    """Describe the block assignment for one media file.

    Attributes:
        file_name: Basename of the media file.
        dominant_block: Winning block assignment chosen for the file.
        point_count: Number of GPS points considered for the assignment.
        block_counts: Per-block vote counts accumulated from the GPS track.
        point_blocks: Block label assigned to each sampled GPS point.
        derived_from_file: Optional sampled-file name used to derive the assignment.
        nearest_block: Closest known block when no dominant assignment is available.
        nearest_block_dist_m: Distance in meters to ``nearest_block`` when computed.
        gps_point: Representative longitude/latitude point for report output.
        gps_warnings: Human-readable warnings about suspect GPS evidence.
    """

    file_name: str
    dominant_block: str
    point_count: int
    block_counts: Counter[str]
    point_blocks: list[str]
    derived_from_file: str = ""
    nearest_block: str | None = None
    nearest_block_dist_m: float | None = None
    gps_point: tuple[float, float] | None = None
    gps_warnings: list[str] = field(default_factory=list)


@dataclass
class MediaSet:
    """Group media files that are processed as one sorter set.

    Attributes:
        source: Source identifier or folder label for the set.
        mode: Processing mode used to interpret the set contents.
        set_path: Root path for the logical set.
        media_files: Media files processed together in sorted order.
    """

    source: str
    mode: str
    set_path: Path
    media_files: list[Path]


@dataclass
class S3Context:
    """Carry S3-backed discovery state for a sorter run.

    Attributes:
        bucket: Source S3 bucket name.
        prefix: Source S3 prefix scanned for media.
        endpoint_url: Optional custom S3 endpoint.
        virtual_root: Synthetic root path used when presenting S3 keys as local paths.
        temp_root: Temporary local staging root for downloaded S3 objects.
        keys: Ordered S3 object keys discovered for the run.
        key_set: Set view of ``keys`` for fast membership checks.
        object_map: Raw inventory metadata keyed by S3 object key.
    """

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
    """Hold the report paths emitted by the sorter.

    Attributes:
        report_text_path: Human-readable text report path.
        json_report_path: Persistent machine-readable report path.
        progress_report_path: In-flight progress payload path.
        previous_json_path: Optional previously downloaded JSON report used for diffing.
    """

    report_text_path: Path
    json_report_path: Path
    progress_report_path: Path
    previous_json_path: Path | None


@dataclass
class SorterInputContext:
    """Describe the resolved input root and any temporary S3 state.

    Attributes:
        unsorted_root: Resolved local or staged root containing unsorted media.
        s3_mode: Whether the current run is operating against staged S3 objects.
        s3ctx: Optional S3 discovery/staging context.
        temp_dir_ctx: Optional temporary-directory owner that must survive for the run.
    """

    unsorted_root: Path
    s3_mode: bool
    s3ctx: S3Context | None
    temp_dir_ctx: tempfile.TemporaryDirectory[str] | None


@dataclass(frozen=True)
class ExiftoolRuntime:
    """Describe the exiftool executable selected for a run.

    Attributes:
        path: Resolved exiftool executable path, if one was found.
        enabled: Whether embedded-metadata extraction is active for the run.
    """

    path: str | None
    enabled: bool
