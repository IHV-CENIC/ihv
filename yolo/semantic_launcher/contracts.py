"""Validate source and run identities for the CVAT dense-video workflow.

The run ID includes the immutable S3 source identity, selected video streams,
and label profile. A repeated request therefore returns the same run.
"""

from __future__ import annotations

import hashlib
import json

SOURCE_ROOTS = ("IHV/SORTED/", "IHV_UPLOAD/_unsorted/")
VIDEO_SUFFIXES = (".mp4", ".insv")
PROFILE = "vineyard-11-v1"
OUTPUT_ROOT = "_cvat/semantic/selfservice"
FINAL_LABELS = (
    "canopy",
    "sky",
    "dirt",
    "ground_cover",
    "pole",
    "fence_post",
    "trunk",
    "pipe",
    "cluster",
    "human",
    "vehicle",
)
GPU_LABELS = tuple(label for label in FINAL_LABELS if label != "dirt") + ("bare_soil",)


def validate_source_key(key: str) -> str:
    """Return a valid sorted or unsorted S3 video key.

    Raises:
        ValueError: If the key is outside the two source roots or is not a video.
    """

    if not isinstance(key, str) or not key.startswith(SOURCE_ROOTS):
        raise ValueError("select a video in the sorted or unsorted IHV source storage")
    if (
        "\\" in key
        or any(ord(char) < 32 for char in key)
        or any(part in ("", ".", "..") for part in key.split("/"))
        or not key.lower().endswith(VIDEO_SUFFIXES)
    ):
        raise ValueError("select an MP4 or Insta360 video with a valid S3 path")
    return key


def inspection_id(key: str, etag: str, size: int) -> str:
    """Identify the exact source object selected for inspection."""

    validate_source_key(key)
    if not etag or size < 1:
        raise ValueError("the selected source has no usable object identity")
    value = json.dumps([key, etag, size], separators=(",", ":"))
    return hashlib.sha256(value.encode()).hexdigest()[:20]


def selected_streams(raw: list[int], available: list[int]) -> tuple[int, ...]:
    """Validate one or two distinct video-stream ordinals in source order."""

    if not isinstance(raw, list) or not 1 <= len(raw) <= 2:
        raise ValueError("select one or two camera streams")
    if any(type(value) is not int for value in raw) or len(set(raw)) != len(raw):
        raise ValueError("camera streams must be distinct video indexes")
    if not set(raw) <= set(available):
        raise ValueError("a selected camera stream is not in this source")
    return tuple(sorted(raw))


def run_id(
    source_id: str, streams: tuple[int, ...], revision: str, profile: str = PROFILE
) -> str:
    """Identify a deterministic candidate run for one source and label profile."""

    if len(source_id) != 20 or any(char not in "0123456789abcdef" for char in source_id):
        raise ValueError("invalid inspected source ID")
    if not streams or len(streams) > 2 or tuple(sorted(set(streams))) != streams:
        raise ValueError("invalid selected streams")
    if profile != PROFILE:
        raise ValueError("unknown label profile")
    if len(revision) != 64 or any(char not in "0123456789abcdef" for char in revision):
        raise ValueError("invalid launch profile revision")
    value = json.dumps([source_id, streams, profile, revision], separators=(",", ":"))
    return hashlib.sha256(value.encode()).hexdigest()[:20]


def output_prefix(identifier: str) -> str:
    """Return the private S3 prefix for one candidate run."""

    if len(identifier) != 20 or any(char not in "0123456789abcdef" for char in identifier):
        raise ValueError("invalid run ID")
    return f"{OUTPUT_ROOT}/runs/{identifier}"


def shards(segment_counts: list[int], per_shard: int = 4) -> list[dict[str, int]]:
    """Partition each selected output stream into bounded GPU shards."""

    if not 1 <= len(segment_counts) <= 2 or per_shard < 1:
        raise ValueError("invalid video shard configuration")
    if any(type(count) is not int or not 1 <= count <= 999 for count in segment_counts):
        raise ValueError("invalid segment count")
    return [
        {"stream": stream, "start": start, "end": min(start + per_shard, count)}
        for stream, count in enumerate(segment_counts)
        for start in range(0, count, per_shard)
    ]
