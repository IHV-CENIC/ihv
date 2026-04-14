"""Additional branch coverage for standalone splat Python CLI helpers."""

from __future__ import annotations

import argparse
import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests.test_helper_scripts_test_support import (
    BLOCKS_PREFIXES,
    CLI_UTILS,
    EXTRACT_VIDEO_FRAMES,
)


class SplatCliHelperBranchCoverageTests(unittest.TestCase):
    """Cover error and validation branches in the standalone splat Python CLIs."""

    def test_cli_utils_run_logged_subprocess_logs_command_on_success(self) -> None:
        logged_messages: list[str] = []

        with patch.object(
            CLI_UTILS.subprocess,
            "run",
            return_value=subprocess.CompletedProcess(["demo"], 0, stdout="ok", stderr=""),
        ) as run_mock:
            result = CLI_UTILS.run_logged_subprocess(
                ["demo", "--flag"],
                error_message="demo failed",
                logger=logged_messages.append,
                log_command=True,
            )

        assert result is not None
        self.assertEqual(result.stdout, "ok")
        self.assertEqual(logged_messages, ["Command: demo --flag"])
        run_mock.assert_called_once_with(
            ["demo", "--flag"],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_cli_utils_run_logged_subprocess_logs_failures(self) -> None:
        logged_messages: list[str] = []
        failure = subprocess.CalledProcessError(2, ["demo"], stderr="boom")

        with patch.object(
            CLI_UTILS.subprocess,
            "run",
            side_effect=failure,
        ):
            result = CLI_UTILS.run_logged_subprocess(
                ["demo"],
                error_message="demo failed",
                logger=logged_messages.append,
            )

        self.assertIsNone(result)
        self.assertEqual(logged_messages, ["ERROR: demo failed", "stderr: boom"])

    def test_extract_video_frames_uses_interval_filter_and_failure_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_video = root / "input.mp4"
            input_video.write_bytes(b"video")
            output_dir = root / "frames"

            with patch.object(
                EXTRACT_VIDEO_FRAMES,
                "run_logged_subprocess",
                return_value=None,
            ) as run_logged:
                success = EXTRACT_VIDEO_FRAMES.extract_frames_ffmpeg(
                    input_video,
                    output_dir,
                    interval=30,
                    quality=90,
                    prefix="frame",
                )

        self.assertFalse(success)
        self.assertIn("select='not(mod(n\\,30))'", run_logged.call_args.args[0])
        self.assertIn("-vsync", run_logged.call_args.args[0])

    def test_extract_video_frames_handles_probe_failure_and_invalid_probe_output(self) -> None:
        with patch.object(
            EXTRACT_VIDEO_FRAMES,
            "run_logged_subprocess",
            return_value=None,
        ):
            self.assertIsNone(EXTRACT_VIDEO_FRAMES.get_video_info(Path("/tmp/input.mp4")))

        with patch.object(
            EXTRACT_VIDEO_FRAMES,
            "run_logged_subprocess",
            return_value=subprocess.CompletedProcess(
                ["ffprobe"],
                0,
                stdout="bad,data",
                stderr="",
            ),
        ):
            self.assertIsNone(EXTRACT_VIDEO_FRAMES.get_video_info(Path("/tmp/input.mp4")))

    def test_extract_video_frames_run_with_args_rejects_invalid_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_video = root / "input.mp4"
            input_video.write_bytes(b"video")

            self.assertEqual(
                EXTRACT_VIDEO_FRAMES.run_with_args(
                    argparse.Namespace(
                        input=[str(input_video)],
                        output=str(root / "frames"),
                        fps=1.0,
                        interval=10,
                        quality=95,
                        prefix="frame",
                    )
                ),
                1,
            )
            self.assertEqual(
                EXTRACT_VIDEO_FRAMES.run_with_args(
                    argparse.Namespace(
                        input=[str(input_video)],
                        output=str(root / "frames"),
                        fps=None,
                        interval=None,
                        quality=101,
                        prefix="frame",
                    )
                ),
                1,
            )
            self.assertEqual(
                EXTRACT_VIDEO_FRAMES.run_with_args(
                    argparse.Namespace(
                        input=[str(root / "missing.mp4")],
                        output=str(root / "frames"),
                        fps=None,
                        interval=None,
                        quality=95,
                        prefix="frame",
                    )
                ),
                1,
            )

    def test_extract_video_frames_run_with_args_uses_multi_video_prefixes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first_video = root / "first.mp4"
            second_video = root / "second.mp4"
            first_video.write_bytes(b"video")
            second_video.write_bytes(b"video")
            output_dir = root / "frames"
            output_dir.mkdir()
            (output_dir / "frame_000001.jpg").write_bytes(b"jpg")

            with (
                patch.object(
                    EXTRACT_VIDEO_FRAMES,
                    "get_video_info",
                    return_value={"fps": 1.0, "duration": 2.0, "frame_count": 3},
                ),
                patch.object(
                    EXTRACT_VIDEO_FRAMES,
                    "extract_frames_ffmpeg",
                    side_effect=[True, False],
                ) as extract_frames,
            ):
                exit_code = EXTRACT_VIDEO_FRAMES.run_with_args(
                    argparse.Namespace(
                        input=[str(first_video), str(second_video)],
                        output=str(output_dir),
                        fps=None,
                        interval=15,
                        quality=95,
                        prefix="frame",
                    )
                )

        self.assertEqual(exit_code, 1)
        self.assertEqual(
            [call.kwargs["prefix"] for call in extract_frames.call_args_list],
            ["frame_first_", "frame_second_"],
        )

    def test_blocks_prefixes_prefers_repo_local_kml_dir_and_mkdir_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_root = root / "repo"
            blocks_dir = repo_root / "ihv" / "blocks"
            blocks_dir.mkdir(parents=True)
            (blocks_dir / "N.kml").write_text("<kml />", encoding="utf-8")

            self.assertEqual(BLOCKS_PREFIXES._default_kml_dir(repo_root), blocks_dir)

            runpy_root = repo_root / "splat" / "scripts" / "storage"
            runpy_root.mkdir(parents=True)
            output_root = repo_root / "output"

            with patch.object(BLOCKS_PREFIXES.Path, "resolve", return_value=runpy_root):
                exit_code = BLOCKS_PREFIXES.run_with_args(
                    argparse.Namespace(
                        kml_dir=None,
                        date=None,
                        root=output_root,
                        mkdir=False,
                        mkdir_blocks=True,
                    )
                )

            self.assertEqual(exit_code, 0)
            self.assertTrue((output_root / "BLOCKS" / ".gitkeep").exists())
            self.assertTrue((output_root / "BLOCKS" / "N" / ".gitkeep").exists())

    def test_blocks_prefixes_validates_kml_inputs_and_date_requirement(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            empty_dir = root / "empty"
            empty_dir.mkdir()

            with self.assertRaisesRegex(SystemExit, "KML dir not found"):
                BLOCKS_PREFIXES.run_with_args(
                    argparse.Namespace(
                        kml_dir=root / "missing",
                        date="2026-01-08",
                        root=root,
                        mkdir=False,
                        mkdir_blocks=False,
                    )
                )

            with self.assertRaisesRegex(SystemExit, "No .kml files found"):
                BLOCKS_PREFIXES.run_with_args(
                    argparse.Namespace(
                        kml_dir=empty_dir,
                        date="2026-01-08",
                        root=root,
                        mkdir=False,
                        mkdir_blocks=False,
                    )
                )

            populated_dir = root / "kml"
            populated_dir.mkdir()
            (populated_dir / "N.kml").write_text("<kml />", encoding="utf-8")

            with self.assertRaisesRegex(SystemExit, "--date is required"):
                BLOCKS_PREFIXES.run_with_args(
                    argparse.Namespace(
                        kml_dir=populated_dir,
                        date=None,
                        root=root,
                        mkdir=True,
                        mkdir_blocks=False,
                    )
                )

    def test_blocks_prefixes_prints_and_creates_date_directories(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            kml_dir = root / "kml"
            kml_dir.mkdir()
            (kml_dir / "N.kml").write_text("<kml />", encoding="utf-8")
            stdout = io.StringIO()

            with redirect_stdout(stdout):
                exit_code = BLOCKS_PREFIXES.run_with_args(
                    argparse.Namespace(
                        kml_dir=kml_dir,
                        date="2026-01-08",
                        root=root / "out",
                        mkdir=True,
                        mkdir_blocks=False,
                    )
                )

            self.assertEqual(exit_code, 0)
            self.assertEqual(stdout.getvalue().splitlines(), ["BLOCKS/N/2026-01-08/images/"])
            self.assertTrue((root / "out" / "BLOCKS" / "N" / "2026-01-08" / "images").is_dir())


if __name__ == "__main__":
    unittest.main()
