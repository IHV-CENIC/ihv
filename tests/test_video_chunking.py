"""Tests for video chunking helpers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from ihv.chunking import VideoTextSegment, chunk_video_segments  # noqa: E402


class VideoChunkingTests(unittest.TestCase):
    """Validate chunking behavior for video segments."""

    def test_time_ranges_are_preserved(self) -> None:
        segments = [
            VideoTextSegment(
                source_path="videos/demo.mp4",
                t_start=0.0,
                t_end=5.0,
                text="one two",
            ),
            VideoTextSegment(
                source_path="videos/demo.mp4",
                t_start=5.0,
                t_end=10.0,
                text="three four five",
            ),
            VideoTextSegment(
                source_path="videos/demo.mp4",
                t_start=10.0,
                t_end=15.0,
                text="six seven",
            ),
        ]

        chunks = chunk_video_segments(
            segments,
            last_modified="2026-01-21T00:00:00+00:00",
            target_tokens=5,
            overlap_tokens=0,
        )

        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0].t_start, 0.0)
        self.assertEqual(chunks[0].t_end, 10.0)
        self.assertEqual(chunks[1].t_start, 10.0)
        self.assertEqual(chunks[1].t_end, 15.0)


if __name__ == "__main__":
    unittest.main()
