"""Tests for split-candidate section payload helpers."""

from __future__ import annotations

from ingestion.intake.split_candidates.evidence import CaptureGroup
from ingestion.intake.split_candidates.sections import (
    SplitCandidatePoint,
    block_sections,
    revisited_point_count,
    shared_context_payload,
)


def test_block_sections_summarizes_contiguous_points_and_capture_media() -> None:
    """Contiguous block runs should include section bounds and media summaries."""

    sections = block_sections(
        [
            _point("H4", 0, "flight.SRT"),
            _point("H4", 1, "flight.SRT"),
            _point("H5", 2, "flight.SRT"),
        ],
        total_point_count=4,
        capture_groups={
            0: CaptureGroup("DJI_0001.JPG", "2026-03-03T15:00:01", 2),
            1: CaptureGroup("DJI_0002.JPG", "2026-03-03T15:00:02", 1),
            2: CaptureGroup("DJI_0003.JPG", "2026-03-03T15:00:03", 3),
        },
    )

    assert sections == [
        {
            "block_id": "H4",
            "end_file": "DJI_0002.JPG",
            "end_index": 1,
            "end_timestamp": "2026-03-03T15:00:02",
            "media_file_count": 3,
            "percent": 50.0,
            "point_count": 2,
            "primary_media_file_count": 2,
            "relative_paths": ["flight.SRT"],
            "source_counts": {"sidecar_gps": 2},
            "start_file": "DJI_0001.JPG",
            "start_index": 0,
            "start_timestamp": "2026-03-03T15:00:01",
        },
        {
            "block_id": "H5",
            "end_file": "DJI_0003.JPG",
            "end_index": 2,
            "end_timestamp": "2026-03-03T15:00:03",
            "media_file_count": 3,
            "percent": 25.0,
            "point_count": 1,
            "primary_media_file_count": 1,
            "relative_paths": ["flight.SRT"],
            "source_counts": {"sidecar_gps": 1},
            "start_file": "DJI_0003.JPG",
            "start_index": 2,
            "start_timestamp": "2026-03-03T15:00:03",
        },
    ]


def test_shared_context_payload_reports_context_blocks_and_media() -> None:
    """Excluded context points should retain duplicated media and block details."""

    payload = shared_context_payload(
        [
            _point("H2", 1, "flight.SRT"),
            _point("I", 2, "flight.SRT"),
        ],
        capture_groups={
            1: CaptureGroup("DJI_0002.JPG", "2026-03-03T15:00:02", 1),
            2: CaptureGroup("DJI_0003.JPG", "2026-03-03T15:00:03", 1),
        },
    )

    assert payload == {
        "block_counts": {"H2": 1, "I": 1},
        "end_file": "DJI_0003.JPG",
        "end_timestamp": "2026-03-03T15:00:03",
        "media_file_count": 2,
        "point_count": 2,
        "primary_media_file_count": 2,
        "start_file": "DJI_0002.JPG",
        "start_timestamp": "2026-03-03T15:00:02",
    }


def test_revisited_point_count_counts_later_returns_to_seen_blocks() -> None:
    """Only points in later sections for already-seen blocks count as overlap."""

    assert (
        revisited_point_count(
            [
                {"block_id": "H4", "point_count": 3},
                {"block_id": "H5", "point_count": 2},
                {"block_id": "H4", "point_count": 1},
            ]
        )
        == 1
    )


def _point(
    block_id: str,
    evidence_index: int,
    relative_path: str,
) -> SplitCandidatePoint:
    """Build one split candidate point for a block and evidence index."""

    return SplitCandidatePoint(
        block_id=block_id,
        evidence_index=evidence_index,
        relative_path=relative_path,
        source="sidecar_gps",
    )
