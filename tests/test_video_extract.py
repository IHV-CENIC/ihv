"""Focused tests for shared video extraction helpers."""

from __future__ import annotations

import tempfile
import types
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from tests.test_ihv_module_loaders import load_ihv_source_module


def load_video_extract_module(
    module_name: str,
    *,
    image_extract_module: object | None = None,
    subprocess_helpers_module: object | None = None,
) -> Any:
    """Load `video_extract.py` with optional extraction and subprocess stubs."""
    if image_extract_module is None:
        image_extract_module = types.SimpleNamespace(
            extract_image_text=lambda *args, **kwargs: types.SimpleNamespace(
                ocr_text=None,
                caption=None,
            )
        )
    if subprocess_helpers_module is None:
        subprocess_helpers_module = types.SimpleNamespace(
            require_binary=lambda name: name,
            run_process=lambda args: "",
        )

    return load_ihv_source_module(
        module_name,
        "video_extract.py",
        stub_modules={
            "ihv.image_extract": image_extract_module,
            "ihv.subprocess_helpers": subprocess_helpers_module,
        },
    )


class VideoExtractTests(unittest.TestCase):
    """Exercise the shared ffprobe, ffmpeg, and transcript shaping helpers."""

    def test_format_timestamp_and_transcript_segments(self) -> None:
        video_extract = load_video_extract_module("test_video_extract_format_module")

        self.assertEqual(video_extract.format_timestamp(-1.0), "00:00.00")
        self.assertEqual(video_extract.format_timestamp(65.25), "01:05.25")
        self.assertEqual(video_extract.format_timestamp(3661.0), "01:01:01.00")

        segments = video_extract.build_transcript_segments(
            source_path="videos/demo.mp4",
            transcript_segments=[
                {"start": 0.0, "end": 1.0, "text": " hello "},
                {"start": 1.0, "end": 2.0, "text": "   "},
            ],
        )

        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].t_start, 0.0)
        self.assertIn("Transcript [00:00.00-00:01.00]", segments[0].text)

    def test_extract_keyframes_uses_time_base_and_filters_invalid_pts(self) -> None:
        video_extract = load_video_extract_module("test_video_extract_frames_module")

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            output_dir = temp_root / "frames"
            output_dir.mkdir()
            video_path = temp_root / "demo.mp4"
            video_path.write_bytes(b"video")

            with (
                patch.object(video_extract, "require_binary", return_value="ffmpeg"),
                patch.object(video_extract, "probe_time_base", return_value=0.5),
                patch.object(video_extract, "run_process") as run_process,
            ):

                def fake_run_process(args: list[str]) -> str:
                    if str(output_dir / "keyframe_%d.jpg") in args:
                        (output_dir / "keyframe_2.jpg").write_bytes(b"img")
                        (output_dir / "keyframe_bad.jpg").write_bytes(b"img")
                        (output_dir / "keyframe_4.jpg").write_bytes(b"img")
                    return ""

                run_process.side_effect = fake_run_process
                frames = video_extract.extract_keyframes(
                    video_path=video_path,
                    output_dir=output_dir,
                    mode="interval",
                    interval_seconds=2.0,
                    max_frames=1,
                )

        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].t_seconds, 1.0)

    def test_build_keyframe_segments_uses_ocr_and_caption_text(self) -> None:
        video_extract = load_video_extract_module(
            "test_video_extract_segments_module",
            image_extract_module=types.SimpleNamespace(
                extract_image_text=lambda *args, **kwargs: types.SimpleNamespace(
                    ocr_text="readable text",
                    caption="frame caption",
                )
            ),
        )

        frame = video_extract.VideoFrame(path=Path("frame.jpg"), t_seconds=2.0)
        segments = video_extract.build_keyframe_segments(
            source_path="videos/demo.mp4",
            frames=[frame],
            use_ocr=True,
            use_caption=True,
        )

        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].frame_path, "frame.jpg")
        self.assertIn("Keyframe [00:02.00]", segments[0].text)
        self.assertIn("OCR: readable text", segments[0].text)
        self.assertIn("Caption: frame caption", segments[0].text)


if __name__ == "__main__":
    unittest.main()
