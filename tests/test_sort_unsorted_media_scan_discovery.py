"""Sorter discovery regression tests for local and S3 source routing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.test_sort_unsorted_media_test_support import MODELS, SCAN_DISCOVERY


class SortUnsortedMediaScanDiscoveryTests(unittest.TestCase):
    """Validate direct sorter discovery behavior without orchestration patches."""

    def test_discover_sets_prefers_insv_and_keeps_unmatched_i360_videos(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            unsorted_root = Path(temp_dir) / "unsorted"
            camera_dir = unsorted_root / "I360" / "Camera01"
            camera_dir.mkdir(parents=True)

            preferred_video = camera_dir / "VID_20260107_120100_00_001.insv"
            duplicate_video = camera_dir / "VID_20260107_120100_00_001.mp4"
            passthrough_video = camera_dir / "manual_capture.mov"
            preferred_video.write_bytes(b"video")
            duplicate_video.write_bytes(b"video")
            passthrough_video.write_bytes(b"video")

            sets = SCAN_DISCOVERY.discover_sets(
                unsorted_root,
                include_sources={"i360"},
            )

        self.assertEqual([media_set.mode for media_set in sets], ["i360-video-set"] * 2)
        self.assertEqual(
            [media_set.set_path.name for media_set in sets],
            [preferred_video.name, passthrough_video.name],
        )
        self.assertEqual(sets[0].media_files, [preferred_video])
        self.assertEqual(sets[1].media_files, [passthrough_video])

    def test_discover_sets_from_s3_builds_child_and_loose_drone_sets(self) -> None:
        virtual_root = Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted")
        s3ctx = MODELS.S3Context(
            bucket="ihv-cenic",
            prefix="IHV_UPLOAD/_unsorted",
            endpoint_url=None,
            virtual_root=virtual_root,
            temp_root=Path("/__tmp__"),
            keys=[
                "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/frame_0001.JPG",
                "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/frame_0002.JPG",
                "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/flight.mov",
                "IHV_UPLOAD/_unsorted/M3M/loose_frame.JPG",
            ],
            key_set={
                "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/frame_0001.JPG",
                "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/frame_0002.JPG",
                "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/flight.mov",
                "IHV_UPLOAD/_unsorted/M3M/loose_frame.JPG",
            },
            object_map={},
        )

        sets = SCAN_DISCOVERY.discover_sets_from_s3(
            s3ctx,
            include_sources={"m3m"},
        )

        self.assertEqual(
            [media_set.mode for media_set in sets],
            [
                "i360-video-set",
                "folder-set",
                "folder-set",
            ],
        )
        self.assertEqual(
            sets[0].set_path,
            virtual_root / "M3M" / "DJI_202603130000_001" / "flight.mov",
        )
        self.assertEqual(
            sets[1].set_path,
            virtual_root / "M3M" / "DJI_202603130000_001",
        )
        self.assertEqual(
            [path.name for path in sets[1].media_files],
            ["frame_0001.JPG", "frame_0002.JPG"],
        )
        self.assertEqual(sets[2].set_path, virtual_root / "M3M")
        self.assertEqual([path.name for path in sets[2].media_files], ["loose_frame.JPG"])


if __name__ == "__main__":
    unittest.main()
