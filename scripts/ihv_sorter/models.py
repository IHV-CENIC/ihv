"""Shared dataclasses for the unsorted-media sorter helpers."""

from __future__ import annotations

import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class FileAssignment:
    file_name: str
    dominant_block: str
    point_count: int
    block_counts: Counter[str]
    point_blocks: list[str]
    inferred_from: str = ""


@dataclass
class MediaSet:
    source: str
    mode: str
    set_path: Path
    media_files: list[Path]


@dataclass
class S3Context:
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
    report_text_path: Path
    json_report_path: Path
    progress_report_path: Path
    previous_json_path: Path | None


@dataclass
class SorterInputContext:
    unsorted_root: Path
    s3_mode: bool
    s3ctx: S3Context | None
    temp_dir_ctx: tempfile.TemporaryDirectory[str] | None


@dataclass(frozen=True)
class ExiftoolRuntime:
    path: str | None
    enabled: bool
