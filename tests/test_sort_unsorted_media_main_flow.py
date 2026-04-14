"""Sorter S3-localization and main-flow regression tests."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_sort_unsorted_media_test_support import (
    GPS_LOCALIZATION,
    KML_DIR,
    MODELS,
    MODULE_PATH,
    SORTER,
)


class SortUnsortedMediaMainFlowTests(unittest.TestCase):
    """Validate sorter S3 download helpers and the main entrypoint flow."""

    def test_s3_media_context_removes_downloaded_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            s3ctx = MODELS.S3Context(
                bucket="ihv-cenic",
                prefix="IHV_UPLOAD/_unsorted",
                endpoint_url=None,
                virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
                temp_root=temp_root,
                keys=[
                    "IHV_UPLOAD/_unsorted/I360/clip.mp4",
                    "IHV_UPLOAD/_unsorted/I360/clip.gpx",
                ],
                key_set={
                    "IHV_UPLOAD/_unsorted/I360/clip.mp4",
                    "IHV_UPLOAD/_unsorted/I360/clip.gpx",
                },
                object_map={},
            )

            def fake_download(_: object, rel_posix: str) -> Path:
                local_path = temp_root / rel_posix
                local_path.parent.mkdir(parents=True, exist_ok=True)
                local_path.write_text(rel_posix, encoding="utf-8")
                return local_path

            virtual_media = s3ctx.virtual_root / "I360" / "clip.mp4"
            sidecar_path = temp_root / "I360" / "clip.gpx"

            with patch.object(GPS_LOCALIZATION, "s3_download_rel", side_effect=fake_download):
                with GPS_LOCALIZATION.ensure_s3_media_local(
                    s3ctx,
                    virtual_media,
                ) as local_media:
                    self.assertTrue(local_media.exists())
                    self.assertTrue(sidecar_path.exists())

            self.assertFalse((temp_root / "I360" / "clip.mp4").exists())
            self.assertFalse(sidecar_path.exists())
            self.assertFalse((temp_root / "I360").exists())

    def test_s3_download_rel_retries_after_partial_download(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            s3ctx = MODELS.S3Context(
                bucket="ihv-cenic",
                prefix="IHV_UPLOAD/_unsorted",
                endpoint_url=None,
                virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
                temp_root=temp_root,
                keys=["IHV_UPLOAD/_unsorted/I360/clip.mp4"],
                key_set={"IHV_UPLOAD/_unsorted/I360/clip.mp4"},
                object_map={},
            )
            local_path = temp_root / "I360" / "clip.mp4"
            attempts = 0

            def fake_run(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
                nonlocal attempts
                attempt = attempts
                attempts += 1
                if attempt == 0:
                    local_path.parent.mkdir(parents=True, exist_ok=True)
                    local_path.write_text("partial", encoding="utf-8")
                    return subprocess.CompletedProcess(
                        cmd,
                        1,
                        stdout="",
                        stderr="IncompleteRead(10 bytes read, 5 more expected)",
                    )

                self.assertFalse(local_path.exists())
                local_path.parent.mkdir(parents=True, exist_ok=True)
                local_path.write_text("complete", encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with patch.object(GPS_LOCALIZATION, "run_quiet_command", side_effect=fake_run):
                with patch.object(GPS_LOCALIZATION.time, "sleep") as sleep_mock:
                    result = GPS_LOCALIZATION.s3_download_rel(s3ctx, "I360/clip.mp4")

            self.assertEqual(result, local_path)
            self.assertEqual(local_path.read_text(encoding="utf-8"), "complete")
            sleep_mock.assert_called_once_with(
                GPS_LOCALIZATION.S3_DOWNLOAD_RETRY_DELAYS_SECONDS[0]
            )

    def test_s3_download_rel_includes_endpoint_url_in_aws_cli_command(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            s3ctx = MODELS.S3Context(
                bucket="ihv-cenic",
                prefix="IHV_UPLOAD/_unsorted",
                endpoint_url="https://rgw.example.test",
                virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
                temp_root=temp_root,
                keys=["IHV_UPLOAD/_unsorted/I360/clip.mp4"],
                key_set={"IHV_UPLOAD/_unsorted/I360/clip.mp4"},
                object_map={},
            )
            seen_cmds: list[list[str]] = []

            def fake_run(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
                seen_cmds.append(cmd)
                local_path = temp_root / "I360" / "clip.mp4"
                local_path.parent.mkdir(parents=True, exist_ok=True)
                local_path.write_text("complete", encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with patch.object(GPS_LOCALIZATION, "run_quiet_command", side_effect=fake_run):
                result = GPS_LOCALIZATION.s3_download_rel(s3ctx, "I360/clip.mp4")

            self.assertEqual(result, temp_root / "I360" / "clip.mp4")
            self.assertEqual(
                seen_cmds,
                [
                    [
                        "aws",
                        "--endpoint-url",
                        "https://rgw.example.test",
                        "s3",
                        "cp",
                        "--no-progress",
                        "s3://ihv-cenic/IHV_UPLOAD/_unsorted/I360/clip.mp4",
                        str(temp_root / "I360" / "clip.mp4"),
                    ]
                ],
            )

    def test_s3_download_rel_cleans_partial_file_after_final_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            s3ctx = MODELS.S3Context(
                bucket="ihv-cenic",
                prefix="IHV_UPLOAD/_unsorted",
                endpoint_url=None,
                virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
                temp_root=temp_root,
                keys=["IHV_UPLOAD/_unsorted/I360/clip.mp4"],
                key_set={"IHV_UPLOAD/_unsorted/I360/clip.mp4"},
                object_map={},
            )
            local_path = temp_root / "I360" / "clip.mp4"

            def fake_run(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
                local_path.parent.mkdir(parents=True, exist_ok=True)
                local_path.write_text("partial", encoding="utf-8")
                return subprocess.CompletedProcess(
                    cmd,
                    1,
                    stdout="",
                    stderr="IncompleteRead(10 bytes read, 5 more expected)",
                )

            with patch.object(GPS_LOCALIZATION, "run_quiet_command", side_effect=fake_run):
                with patch.object(GPS_LOCALIZATION.time, "sleep") as sleep_mock:
                    expected_message = (
                        "Failed to download "
                        "s3://ihv-cenic/IHV_UPLOAD/_unsorted/I360/clip.mp4 after 3 attempts"
                    )
                    with self.assertRaisesRegex(RuntimeError, expected_message):
                        GPS_LOCALIZATION.s3_download_rel(s3ctx, "I360/clip.mp4")

            self.assertFalse(local_path.exists())
            self.assertFalse(local_path.parent.exists())
            self.assertEqual(sleep_mock.call_count, 2)

    def test_parse_folder_sidecar_points_s3_reuses_ranked_candidate_parsing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            s3ctx = MODELS.S3Context(
                bucket="ihv-cenic",
                prefix="IHV_UPLOAD/_unsorted",
                endpoint_url=None,
                virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
                temp_root=temp_root,
                keys=[
                    "IHV_UPLOAD/_unsorted/M3M/set/flight_track.gpx",
                    "IHV_UPLOAD/_unsorted/M3M/set/track.csv",
                    "IHV_UPLOAD/_unsorted/M3M/set/notes.txt",
                ],
                key_set={
                    "IHV_UPLOAD/_unsorted/M3M/set/flight_track.gpx",
                    "IHV_UPLOAD/_unsorted/M3M/set/track.csv",
                    "IHV_UPLOAD/_unsorted/M3M/set/notes.txt",
                },
                object_map={},
            )
            seen_rel_paths: list[str] = []
            seen_parse_paths: list[Path] = []

            def fake_download(_: object, rel_posix: str) -> Path:
                seen_rel_paths.append(rel_posix)
                local_path = temp_root / rel_posix
                local_path.parent.mkdir(parents=True, exist_ok=True)
                local_path.write_text(rel_posix, encoding="utf-8")
                return local_path

            def fake_parse_points_file(path: Path) -> list[tuple[float, float]]:
                seen_parse_paths.append(path)
                if path.suffix == ".gpx":
                    return []
                return [(-122.6, 38.2)]

            with patch.object(GPS_LOCALIZATION, "s3_download_rel", side_effect=fake_download):
                with patch.object(
                    GPS_LOCALIZATION,
                    "parse_points_file",
                    side_effect=fake_parse_points_file,
                ):
                    points = GPS_LOCALIZATION.parse_folder_sidecar_points_s3(
                        s3ctx,
                        s3ctx.virtual_root / "M3M" / "set",
                    )

            self.assertEqual(points, [(-122.6, 38.2)])
            self.assertEqual(
                seen_rel_paths,
                ["M3M/set/flight_track.gpx", "M3M/set/track.csv"],
            )
            self.assertEqual(
                [path.name for path in seen_parse_paths],
                ["flight_track.gpx", "track.csv"],
            )
            self.assertFalse((temp_root / "M3M" / "set" / "flight_track.gpx").exists())
            self.assertFalse((temp_root / "M3M" / "set" / "track.csv").exists())

    def test_parse_folder_sidecar_points_s3_uses_shared_folder_parser(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            s3ctx = MODELS.S3Context(
                bucket="ihv-cenic",
                prefix="IHV_UPLOAD/_unsorted",
                endpoint_url=None,
                virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
                temp_root=temp_root,
                keys=[],
                key_set=set(),
                object_map={},
            )
            virtual_folder = s3ctx.virtual_root / "M3M" / "set"
            local_path = temp_root / "M3M" / "set" / "track.csv"

            with (
                patch.object(
                    GPS_LOCALIZATION,
                    "folder_sidecar_rel_paths",
                    return_value=["M3M/set/track.csv"],
                ) as rel_paths,
                patch.object(
                    GPS_LOCALIZATION,
                    "parse_folder_sidecar_points",
                    return_value=[(-122.6, 38.2)],
                ) as parse_folder,
            ):
                points = GPS_LOCALIZATION.parse_folder_sidecar_points_s3(
                    s3ctx,
                    virtual_folder,
                )

            self.assertEqual(points, [(-122.6, 38.2)])
            rel_paths.assert_called_once_with(s3ctx, virtual_folder)
            parse_folder.assert_called_once()
            self.assertEqual(parse_folder.call_args.args, (virtual_folder,))
            self.assertEqual(
                parse_folder.call_args.kwargs["candidates"],
                ["M3M/set/track.csv"],
            )

            parse_candidate = parse_folder.call_args.kwargs["parse_candidate"]
            with (
                patch.object(
                    GPS_LOCALIZATION,
                    "s3_download_rel",
                    return_value=local_path,
                ) as download,
                patch.object(
                    GPS_LOCALIZATION,
                    "parse_points_file",
                    return_value=[(-122.6, 38.2)],
                ) as parse_points,
                patch.object(GPS_LOCALIZATION, "cleanup_local_temp_path") as cleanup,
            ):
                self.assertEqual(parse_candidate("M3M/set/track.csv"), [(-122.6, 38.2)])

            download.assert_called_once_with(s3ctx, "M3M/set/track.csv")
            parse_points.assert_called_once_with(local_path)
            cleanup.assert_called_once_with(s3ctx.temp_root, local_path)

    def test_main_writes_and_updates_persistent_json_report(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            unsorted_root = temp_root / "unsorted"
            out_dir = temp_root / "out"
            set_dir = unsorted_root / "M3M" / "DJI_202603130000_001"
            set_dir.mkdir(parents=True)
            out_dir.mkdir(parents=True)

            first_file = set_dir / "DJI_20260313000000_0001_D.JPG"
            second_file = set_dir / "DJI_20260313000000_0002_D.JPG"
            third_file = set_dir / "DJI_20260313000000_0003_D.JPG"
            first_file.write_bytes(b"")
            second_file.write_bytes(b"")
            (set_dir / "flight_track.csv").write_text(
                "latitude,longitude\n0,0\n0,0\n",
                encoding="utf-8",
            )

            report_path = out_dir / "SORTED_2026-03-13.txt"
            json_path = out_dir / "unsorted_media_report.json"
            progress_path = out_dir / "unsorted_media_progress.json"
            kml_dir = KML_DIR

            first_argv = [
                str(MODULE_PATH),
                "--unsorted-root",
                str(unsorted_root),
                "--kml-dir",
                str(kml_dir),
                "--output",
                str(report_path),
                "--json-output",
                str(json_path),
                "--progress-json-output",
                str(progress_path),
                "--date",
                "2026-03-13",
                "--folder-density",
                "1",
                "--source",
                "m3m",
                "--no-exiftool",
            ]

            with patch.object(sys, "argv", first_argv):
                exit_code = SORTER.main()
            self.assertEqual(exit_code, 0)
            self.assertTrue(report_path.exists())
            self.assertTrue(json_path.exists())
            self.assertTrue(progress_path.exists())

            first_payload = json.loads(json_path.read_text(encoding="utf-8"))
            first_progress = json.loads(progress_path.read_text(encoding="utf-8"))
            first_report = report_path.read_text(encoding="utf-8")

            self.assertEqual(first_payload["schema_version"], 3)
            self.assertEqual(first_payload["processed_sets"], 1)
            self.assertEqual(first_payload["changes"]["deleted"], [])
            self.assertEqual(first_payload["sets"][0]["set_created"]["date"], "2026-03-13")
            self.assertEqual(
                first_payload["sets"][0]["set_created"]["resolved_via"],
                "filename",
            )
            self.assertEqual(
                first_payload["sets"][0]["set_created"]["filename_date"],
                "2026-03-13",
            )
            self.assertIsNone(first_payload["sets"][0]["set_created"]["metadata_date"])
            self.assertEqual(
                first_payload["sets"][0]["assignment_stats"]["direct_assignments"],
                2,
            )
            self.assertEqual(
                first_payload["sets"][0]["assignment_stats"]["inferred_assignments"],
                0,
            )
            self.assertEqual(first_progress["status"], "completed")
            self.assertEqual(first_progress["processed_sets"], 1)
            self.assertIn(
                "No previous JSON report found; baseline created from this run.",
                first_report,
            )
            self.assertIn("Set created: 2026-03-13 | via filename", first_report)
            self.assertIn(
                "Assignment evidence: 2 direct, 0 inferred, 2 unknown",
                first_report,
            )
            self.assertIn(
                "Set created filename hint: 2026-03-13 | from DJI_20260313000000_0001_D.JPG",
                first_report,
            )
            self.assertNotIn("Timestamp:", first_report)

            first_file.unlink()
            third_file.write_bytes(b"")

            second_argv = [
                str(MODULE_PATH),
                "--unsorted-root",
                str(unsorted_root),
                "--kml-dir",
                str(kml_dir),
                "--output",
                str(report_path),
                "--json-output",
                str(json_path),
                "--progress-json-output",
                str(progress_path),
                "--date",
                "2026-03-13",
                "--folder-density",
                "1",
                "--source",
                "m3m",
                "--no-exiftool",
            ]

            with patch.object(sys, "argv", second_argv):
                exit_code = SORTER.main()
            self.assertEqual(exit_code, 0)

            second_payload = json.loads(json_path.read_text(encoding="utf-8"))
            second_progress = json.loads(progress_path.read_text(encoding="utf-8"))
            second_report = report_path.read_text(encoding="utf-8")

            self.assertEqual(len(second_payload["changes"]["added"]), 1)
            self.assertEqual(len(second_payload["changes"]["deleted"]), 1)
            self.assertEqual(
                second_payload["changes"]["added"][0]["path"],
                "M3M/DJI_202603130000_001/DJI_20260313000000_0003_D.JPG",
            )
            self.assertEqual(
                second_payload["changes"]["deleted"][0]["path"],
                "M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG",
            )
            self.assertIn("Added entries: 1", second_report)
            self.assertIn("Deleted entries: 1", second_report)
            self.assertNotIn("Added entries detail:", second_report)
            self.assertNotIn("Deleted entries detail:", second_report)
            self.assertEqual(second_progress["status"], "completed")
            self.assertEqual(second_progress["processed_sets"], 1)


if __name__ == "__main__":
    unittest.main()
