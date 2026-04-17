"""Additional direct branch coverage for sorter helper modules."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from tests.test_sort_unsorted_media_test_support import (
    GPS_ASSIGNMENT,
    GPS_PARSING,
    MODELS,
    RUNTIME,
    SCAN_DISCOVERY,
)


class DummyProgress:
    """Minimal progress recorder for assignment helper tests."""

    def __init__(self) -> None:
        self.current_file: str | None = None
        self.events: list[dict[str, str | None]] = []

    def write(
        self,
        *,
        status: str,
        phase: str,
        message: str | None = None,
    ) -> None:
        self.events.append(
            {
                "status": status,
                "phase": phase,
                "message": message,
            }
        )


class SortUnsortedMediaBranchCoverageTests(unittest.TestCase):
    """Exercise direct helper branches that are awkward to hit through the main flow."""

    @staticmethod
    def _assignment(
        file_name: str,
        block: str,
        *,
        point_count: int = 1,
        inferred_from: str = "",
    ) -> MODELS.FileAssignment:
        block_counts = (
            Counter({block: point_count}) if block != "UNKNOWN" and point_count else Counter()
        )
        point_blocks = [block] if point_count else []
        return MODELS.FileAssignment(
            file_name=file_name,
            dominant_block=block,
            point_count=point_count,
            block_counts=block_counts,
            point_blocks=point_blocks,
            inferred_from=inferred_from,
        )

    @staticmethod
    def _s3_context(temp_root: Path) -> MODELS.S3Context:
        return MODELS.S3Context(
            bucket="ihv-cenic",
            prefix="IHV_UPLOAD/_unsorted",
            endpoint_url=None,
            virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
            temp_root=temp_root,
            keys=[],
            key_set=set(),
            object_map={},
        )

    def test_expand_sampled_assignments_projects_nearest_samples(self) -> None:
        media_files = [Path(f"/tmp/frame_{index}.jpg") for index in range(4)]
        sampled = {
            0: self._assignment(media_files[0].name, "A", point_count=2),
            3: self._assignment(media_files[3].name, "B", point_count=3),
        }

        assignments = GPS_ASSIGNMENT.expand_sampled_assignments(media_files, sampled)

        self.assertEqual(
            [assignment.dominant_block for assignment in assignments],
            ["A", "A", "B", "B"],
        )
        self.assertEqual(assignments[0].point_count, 2)
        self.assertEqual(assignments[1].point_count, 0)
        self.assertEqual(assignments[1].inferred_from, media_files[0].name)
        self.assertEqual(assignments[2].inferred_from, media_files[3].name)

    def test_assign_file_to_block_uses_exiftool_and_video_sampling(self) -> None:
        media_file = Path("/tmp/clip.mov")

        with (
            patch.object(
                GPS_ASSIGNMENT,
                "extract_sidecar_points",
                return_value=[(-122.5, 38.1)],
            ),
            patch.object(GPS_ASSIGNMENT, "exiftool_points", return_value=[(-122.6, 38.2)]),
            patch.object(
                GPS_ASSIGNMENT,
                "sample_points_at_percent_intervals",
                return_value=[(-122.5, 38.1), (-122.6, 38.2)],
            ) as sample_points,
            patch.object(
                GPS_ASSIGNMENT,
                "blocks_for_point",
                side_effect=[[], ["B", "A"]],
            ) as blocks_for_point,
        ):
            assignment = GPS_ASSIGNMENT.assign_file_to_block(
                media_file,
                {},
                use_exiftool=True,
                exiftool_cmd="exiftool",
                sample_every=5,
                max_points=8,
                block_bounds={"A": [(0.0, 1.0, 0.0, 1.0)]},
            )

        self.assertEqual(assignment.file_name, "clip.mov")
        self.assertEqual(assignment.dominant_block, "A")
        self.assertEqual(assignment.point_count, 2)
        self.assertEqual(assignment.point_blocks, ["UNKNOWN", "A"])
        self.assertEqual(assignment.block_counts, Counter({"A": 1, "B": 1}))
        sample_points.assert_called_once()
        self.assertEqual(blocks_for_point.call_count, 2)

    def test_assign_file_to_block_returns_unknown_without_hits(self) -> None:
        assignment = GPS_ASSIGNMENT.assign_file_to_block(
            Path("/tmp/frame.jpg"),
            {},
            use_exiftool=False,
            exiftool_cmd="exiftool",
            sample_every=1,
            max_points=0,
            block_bounds=None,
        )

        self.assertEqual(assignment.dominant_block, "UNKNOWN")
        self.assertEqual(assignment.point_count, 0)
        self.assertEqual(assignment.block_counts, Counter())
        self.assertEqual(assignment.point_blocks, [])

    def test_assignment_for_point_returns_unknown_outside_polygons(self) -> None:
        assignment = GPS_ASSIGNMENT.assignment_for_point("frame.jpg", 9.0, 9.0, {})

        self.assertEqual(assignment.file_name, "frame.jpg")
        self.assertEqual(assignment.dominant_block, "UNKNOWN")
        self.assertEqual(assignment.block_counts, Counter())
        self.assertEqual(assignment.point_blocks, ["UNKNOWN"])

    def test_assign_folder_files_from_sidecar_returns_empty_without_inputs(self) -> None:
        self.assertEqual(
            GPS_ASSIGNMENT.assign_folder_files_from_sidecar([], [(0.0, 0.0)], {}),
            [],
        )
        self.assertEqual(
            GPS_ASSIGNMENT.assign_folder_files_from_sidecar([Path("/tmp/frame.jpg")], [], {}),
            [],
        )

    def test_assign_folder_media_set_replaces_sidecar_samples_with_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            media_files = [temp_root / f"frame_{index}.jpg" for index in range(3)]
            media_set = MODELS.MediaSet(
                source="M3M",
                mode="folder-set",
                set_path=temp_root / "set",
                media_files=media_files,
            )
            progress = DummyProgress()
            base_assignments = [
                self._assignment(media_files[0].name, "A"),
                self._assignment(media_files[1].name, "A"),
                self._assignment(media_files[2].name, "A"),
            ]

            with (
                patch.object(
                    GPS_ASSIGNMENT,
                    "load_folder_sidecar_points",
                    return_value=[(-122.5, 38.1), (-122.6, 38.2), (-122.7, 38.3)],
                ),
                patch.object(
                    GPS_ASSIGNMENT,
                    "assign_folder_files_from_sidecar",
                    return_value=base_assignments,
                ),
                patch.object(GPS_ASSIGNMENT, "evenly_spaced_indices", return_value=[1, 2]),
                patch.object(
                    GPS_ASSIGNMENT,
                    "assign_media_file_to_block",
                    side_effect=[
                        self._assignment(media_files[1].name, "UNKNOWN", point_count=0),
                        self._assignment(media_files[2].name, "B"),
                    ],
                ),
            ):
                assignments = GPS_ASSIGNMENT.assign_folder_media_set(
                    media_set,
                    media_files=media_files,
                    s3ctx=self._s3_context(temp_root),
                    block_polygons={},
                    use_exiftool=False,
                    exiftool_cmd="exiftool",
                    sample_every=1,
                    max_points=0,
                    block_bounds=None,
                    folder_density=2,
                    force_sidecar_and_metadata=True,
                    progress=progress,
                )

            self.assertEqual(
                [assignment.dominant_block for assignment in assignments],
                ["A", "A", "B"],
            )
        self.assertEqual(progress.events[0]["phase"], "loading_sidecar_points")
        self.assertEqual(progress.events[1]["phase"], "analyzing_file")
        self.assertEqual(progress.current_file, media_files[2].name)

    def test_assign_folder_media_set_without_sidecar_expands_sampled_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            media_files = [temp_root / f"frame_{index}.jpg" for index in range(3)]
            media_set = MODELS.MediaSet(
                source="M3M",
                mode="folder-set",
                set_path=temp_root / "set",
                media_files=media_files,
            )
            progress = DummyProgress()

            with (
                patch.object(GPS_ASSIGNMENT, "load_folder_sidecar_points", return_value=[]),
                patch.object(GPS_ASSIGNMENT, "evenly_spaced_indices", return_value=[0, 2]),
                patch.object(
                    GPS_ASSIGNMENT,
                    "assign_media_file_to_block",
                    side_effect=[
                        self._assignment(media_files[0].name, "A", point_count=2),
                        self._assignment(media_files[2].name, "B", point_count=2),
                    ],
                ),
            ):
                assignments = GPS_ASSIGNMENT.assign_folder_media_set(
                    media_set,
                    media_files=media_files,
                    s3ctx=None,
                    block_polygons={},
                    use_exiftool=False,
                    exiftool_cmd="exiftool",
                    sample_every=1,
                    max_points=0,
                    block_bounds=None,
                    folder_density=2,
                    force_sidecar_and_metadata=False,
                    progress=progress,
                )

            self.assertEqual(
                [assignment.dominant_block for assignment in assignments],
                ["A", "A", "B"],
            )
        self.assertEqual(assignments[1].point_count, 0)
        self.assertEqual(assignments[1].inferred_from, media_files[0].name)
        self.assertEqual(len(progress.events), 2)

    def test_assign_non_folder_media_set_assigns_every_file(self) -> None:
        media_files = [Path("/tmp/one.jpg"), Path("/tmp/two.jpg")]
        progress = DummyProgress()

        with patch.object(
            GPS_ASSIGNMENT,
            "assign_media_file_to_block",
            side_effect=[self._assignment("one.jpg", "A"), self._assignment("two.jpg", "B")],
        ):
            assignments = GPS_ASSIGNMENT.assign_non_folder_media_set(
                media_files,
                s3ctx=None,
                block_polygons={},
                use_exiftool=False,
                exiftool_cmd="exiftool",
                sample_every=1,
                max_points=0,
                block_bounds=None,
                progress=progress,
            )

        self.assertEqual([assignment.dominant_block for assignment in assignments], ["A", "B"])
        self.assertEqual(progress.current_file, "two.jpg")
        self.assertEqual(
            [event["phase"] for event in progress.events],
            ["analyzing_file", "analyzing_file"],
        )

    def test_assign_media_set_routes_folder_and_non_folder_modes(self) -> None:
        folder_media_set = MODELS.MediaSet("M3M", "folder-set", Path("/tmp/folder"), [])
        video_media_set = MODELS.MediaSet("I360", "i360-video-set", Path("/tmp/video.mov"), [])
        progress = DummyProgress()

        with (
            patch.object(
                GPS_ASSIGNMENT,
                "assign_folder_media_set",
                return_value=["folder"],
            ) as assign_folder,
            patch.object(
                GPS_ASSIGNMENT,
                "assign_non_folder_media_set",
                return_value=["non-folder"],
            ) as assign_non_folder,
        ):
            folder_result = GPS_ASSIGNMENT.assign_media_set(
                folder_media_set,
                media_files=[],
                s3ctx=None,
                block_polygons={},
                use_exiftool=False,
                exiftool_cmd="exiftool",
                sample_every=1,
                max_points=0,
                block_bounds=None,
                folder_density=1,
                force_sidecar_and_metadata=False,
                progress=progress,
            )
            video_result = GPS_ASSIGNMENT.assign_media_set(
                video_media_set,
                media_files=[],
                s3ctx=None,
                block_polygons={},
                use_exiftool=False,
                exiftool_cmd="exiftool",
                sample_every=1,
                max_points=0,
                block_bounds=None,
                folder_density=1,
                force_sidecar_and_metadata=False,
                progress=progress,
            )

        self.assertEqual(folder_result, ["folder"])
        self.assertEqual(video_result, ["non-folder"])
        assign_folder.assert_called_once()
        assign_non_folder.assert_called_once()

    def test_parse_kml_polygons_skips_invalid_files_and_coordinates(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "broken.kml").write_text("<kml>", encoding="utf-8")
            (root / "empty.kml").write_text(
                "<kml><Placemark><coordinates>noise</coordinates></Placemark></kml>",
                encoding="utf-8",
            )
            (root / "usable.kml").write_text(
                "<kml><Placemark><coordinates>"
                "noise -122.5,38.1,0 -122.6,38.1,0 -122.6,38.2,0 -122.5,38.1,0"
                "</coordinates></Placemark></kml>",
                encoding="utf-8",
            )

            polygons = GPS_PARSING.parse_kml_polygons(root)

        self.assertEqual(list(polygons.keys()), ["usable"])
        self.assertEqual(len(polygons["usable"][0]), 4)

    def test_parse_gpx_points_handles_parse_errors_and_missing_attributes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bad_path = root / "broken.gpx"
            bad_path.write_text("<gpx>", encoding="utf-8")
            good_path = root / "points.gpx"
            good_path.write_text(
                '<gpx><wpt lat="38.1" /><rtept lat="38.2" lon="-122.6" /></gpx>',
                encoding="utf-8",
            )

            self.assertEqual(GPS_PARSING.parse_gpx_points(bad_path), [])
            self.assertEqual(GPS_PARSING.parse_gpx_points(good_path), [(-122.6, 38.2)])

    def test_parse_csv_points_handles_missing_columns_and_oserror(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            missing_columns = root / "track.csv"
            missing_columns.write_text("x,y\n1,2\n", encoding="utf-8")

            self.assertEqual(GPS_PARSING.parse_csv_points(missing_columns), [])

        with patch.object(GPS_PARSING.Path, "open", side_effect=OSError):
            self.assertEqual(GPS_PARSING.parse_csv_points(Path("/tmp/track.csv")), [])

    def test_parse_srt_points_handles_read_errors_and_coordinate_pairs(self) -> None:
        with patch.object(GPS_PARSING.Path, "read_text", side_effect=OSError):
            self.assertEqual(GPS_PARSING.parse_srt_points(Path("/tmp/track.srt")), [])

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "track.srt"
            path.write_text(
                "latitude: 38.1 longitude: -122.5\n100.0, 50.0\n38.2, -122.6\n",
                encoding="utf-8",
            )

            points = GPS_PARSING.parse_srt_points(path)

        self.assertEqual(points, [(-122.5, 38.1), (-122.6, 38.2)])

    def test_first_parsed_sidecar_points_returns_empty_after_ranked_scan(self) -> None:
        seen_candidates: list[str] = []

        def parse_candidate(candidate: str) -> list[tuple[float, float]]:
            seen_candidates.append(candidate)
            return []

        points = GPS_PARSING.first_parsed_sidecar_points(
            ["a.csv", "flight_track.csv"],
            parse_candidate=parse_candidate,
        )

        self.assertEqual(points, [])
        self.assertEqual(seen_candidates, ["flight_track.csv", "a.csv"])

    def test_parse_folder_sidecar_points_requires_explicit_parser(self) -> None:
        with self.assertRaisesRegex(ValueError, "parse_candidate is required"):
            GPS_PARSING.parse_folder_sidecar_points(
                Path("/tmp/folder"),
                candidates=["track.csv"],
            )

    def test_exiftool_points_handles_errors_and_sampling_for_images(self) -> None:
        with patch.object(GPS_PARSING, "run_quiet_command", side_effect=OSError):
            self.assertEqual(
                GPS_PARSING.exiftool_points("exiftool", Path("/tmp/frame.jpg"), 1, 0),
                [],
            )

        with patch.object(
            GPS_PARSING,
            "run_quiet_command",
            return_value=subprocess.CompletedProcess(
                ["exiftool"],
                1,
                stdout="",
                stderr="boom",
            ),
        ):
            self.assertEqual(
                GPS_PARSING.exiftool_points("exiftool", Path("/tmp/frame.jpg"), 1, 0),
                [],
            )

        with patch.object(
            GPS_PARSING,
            "run_quiet_command",
            return_value=subprocess.CompletedProcess(
                ["exiftool"],
                0,
                stdout="0,0\n38.1,-122.5\ninvalid\n38.2,-122.6\n38.3,-122.7\n",
                stderr="",
            ),
        ) as run_mock:
            points = GPS_PARSING.exiftool_points(
                "exiftool",
                Path("/tmp/frame.jpg"),
                sample_every=2,
                max_points=1,
            )

        self.assertEqual(points, [(-122.7, 38.3)])
        run_mock.assert_called_once_with(
            [
                "exiftool",
                "-n",
                "-GPSLatitude",
                "-GPSLongitude",
                "-p",
                "$GPSLatitude,$GPSLongitude",
                "/tmp/frame.jpg",
            ]
        )

    def test_exiftool_points_accepts_warning_exit_with_video_points(self) -> None:
        with patch.object(
            GPS_PARSING,
            "run_quiet_command",
            return_value=subprocess.CompletedProcess(
                ["exiftool"],
                1,
                stdout="38.1,-122.5\n38.2,-122.6\n",
                stderr="warning: minor metadata issue",
            ),
        ) as run_mock:
            points = GPS_PARSING.exiftool_points(
                "exiftool",
                Path("/tmp/clip.insv"),
                sample_every=1,
                max_points=0,
            )

        self.assertEqual(points, [(-122.5, 38.1), (-122.6, 38.2)])
        run_mock.assert_called_once_with(
            [
                "exiftool",
                "-ee",
                "-n",
                "-GPSLatitude",
                "-GPSLongitude",
                "-p",
                "$GPSLatitude,$GPSLongitude",
                "/tmp/clip.insv",
            ]
        )

    def test_sampling_index_helpers_cover_edge_cases(self) -> None:
        self.assertEqual(GPS_PARSING.sample_points_at_percent_intervals([], 20), [])
        self.assertEqual(
            GPS_PARSING.sample_points_at_percent_intervals([(-122.5, 38.1)], 20),
            [(-122.5, 38.1)],
        )
        self.assertEqual(GPS_PARSING.evenly_spaced_indices(0, 3), [])
        self.assertEqual(GPS_PARSING.evenly_spaced_indices(3, 5), [0, 1, 2])
        self.assertEqual(GPS_PARSING.evenly_spaced_indices(5, 1), [0])
        self.assertEqual(GPS_PARSING.evenly_spaced_indices(5, 4), [0, 1, 3, 4])
        self.assertEqual(GPS_PARSING.aligned_point_indices(0, 4), [])
        self.assertEqual(GPS_PARSING.aligned_point_indices(4, 1), [0])
        self.assertEqual(GPS_PARSING.aligned_point_indices(4, 3), [0, 2, 3])

    def test_default_unsorted_root_prefers_existing_candidates_and_falls_back(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_root = root / "repo"
            repo_root.mkdir()
            home_root = root / "home"
            preferred = (
                repo_root / "splat" / "s3-mount" / "bucket" / "IHV_UPLOAD" / "_unsorted"
            )
            preferred.mkdir(parents=True)

            with patch.object(RUNTIME.Path, "home", return_value=home_root):
                self.assertEqual(RUNTIME.default_unsorted_root(repo_root), preferred)
                preferred.rmdir()
                preferred.parent.rmdir()
                preferred.parent.parent.rmdir()
                preferred.parent.parent.parent.rmdir()
                preferred.parent.parent.parent.parent.rmdir()
                self.assertEqual(
                    RUNTIME.default_unsorted_root(repo_root),
                    home_root / "mnt" / "ihv-cenic" / "IHV_UPLOAD" / "_unsorted",
                )

    def test_parse_s3_uri_strips_prefix_and_rejects_invalid_values(self) -> None:
        self.assertEqual(
            RUNTIME.parse_s3_uri(" s3://demo-bucket/path/to/data/ "),
            ("demo-bucket", "path/to/data"),
        )
        self.assertEqual(RUNTIME.parse_s3_uri("s3://demo-bucket"), ("demo-bucket", ""))
        with self.assertRaisesRegex(ValueError, "Not an s3:// URI"):
            RUNTIME.parse_s3_uri("https://example.test/data")
        with self.assertRaisesRegex(ValueError, "Missing bucket"):
            RUNTIME.parse_s3_uri("s3:///missing")

    def test_aws_cli_json_handles_failure_modes(self) -> None:
        with patch.object(RUNTIME, "run_quiet_command", side_effect=OSError("boom")):
            with self.assertRaisesRegex(RuntimeError, "Failed to execute AWS CLI"):
                RUNTIME.aws_cli_json(["aws"])

        with patch.object(
            RUNTIME,
            "run_quiet_command",
            return_value=subprocess.CompletedProcess(["aws"], 1, stdout="", stderr="nope"),
        ):
            with self.assertRaisesRegex(RuntimeError, "nope"):
                RUNTIME.aws_cli_json(["aws"])

        with patch.object(
            RUNTIME,
            "run_quiet_command",
            return_value=subprocess.CompletedProcess(["aws"], 0, stdout="not-json", stderr=""),
        ):
            with self.assertRaisesRegex(RuntimeError, "Failed to decode AWS CLI JSON output"):
                RUNTIME.aws_cli_json(["aws"])

        with patch.object(
            RUNTIME,
            "run_quiet_command",
            return_value=subprocess.CompletedProcess(
                ["aws"],
                0,
                stdout=json.dumps([1, 2]),
                stderr="",
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "AWS CLI JSON output was not an object"):
                RUNTIME.aws_cli_json(["aws"])

    def test_list_s3_objects_paginates_and_filters_non_dict_items(self) -> None:
        seen_cmds: list[list[str]] = []

        def fake_aws_cli_json(cmd: list[str]) -> dict[str, object]:
            seen_cmds.append(cmd)
            if len(seen_cmds) == 1:
                return {
                    "Contents": [{"Key": "one"}, "skip"],
                    "IsTruncated": True,
                    "NextContinuationToken": "next-token",
                }
            return {
                "Contents": [{"Key": "two"}],
                "IsTruncated": False,
            }

        with patch.object(RUNTIME, "aws_cli_json", side_effect=fake_aws_cli_json):
            objects = RUNTIME.list_s3_objects("demo", "path/to/data", None)

        self.assertEqual(objects, [{"Key": "one"}, {"Key": "two"}])
        self.assertEqual(
            seen_cmds[0],
            [
                "aws",
                "s3api",
                "list-objects-v2",
                "--bucket",
                "demo",
                "--prefix",
                "path/to/data",
            ],
        )
        self.assertIn("--continuation-token", seen_cmds[1])
        self.assertIn("next-token", seen_cmds[1])

    def test_parse_args_builds_parser_defaults(self) -> None:
        expected = argparse.Namespace(marker=True)

        with (
            patch.object(RUNTIME, "repo_root_from_script", return_value=Path("/repo")),
            patch.object(
                RUNTIME,
                "default_unsorted_root",
                return_value=Path("/repo/unsorted"),
            ),
            patch.object(RUNTIME.REPORTING, "current_report_date", return_value="2026-03-14"),
            patch.object(
                RUNTIME.argparse.ArgumentParser,
                "parse_args",
                return_value=expected,
            ) as parse_args,
        ):
            result = RUNTIME.parse_args()

        self.assertIs(result, expected)
        parse_args.assert_called_once_with()

    def test_validate_sorter_paths_accepts_valid_local_and_s3_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            unsorted_root = root / "unsorted"
            kml_dir = root / "kml"
            unsorted_root.mkdir()
            kml_dir.mkdir()

            RUNTIME.validate_sorter_paths(
                unsorted_root=unsorted_root,
                kml_dir=kml_dir,
                s3_mode=False,
            )
            RUNTIME.validate_sorter_paths(
                unsorted_root=root / "missing-for-s3",
                kml_dir=kml_dir,
                s3_mode=True,
            )

    def test_shutil_which_and_homebrew_fallback_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bin_dir = Path(temp_dir)
            exe = bin_dir / "demo-tool"
            exe.write_text("#!/bin/sh\n", encoding="utf-8")
            exe.chmod(0o755)

            with patch.dict(RUNTIME.os.environ, {"PATH": str(bin_dir)}, clear=True):
                self.assertEqual(RUNTIME.shutil_which("demo-tool"), str(exe))

        with (
            patch.object(RUNTIME, "shutil_which", return_value=None),
            patch.object(RUNTIME.Path, "is_file", return_value=True),
            patch.object(RUNTIME.os, "access", return_value=True),
        ):
            runtime = RUNTIME.resolve_exiftool_runtime(None, disable_exiftool=False)

        self.assertEqual(runtime.path, "/opt/homebrew/bin/exiftool")
        self.assertTrue(runtime.enabled)

    def test_extend_sets_covers_unbounded_partial_and_full_limits(self) -> None:
        sets = [1]
        self.assertFalse(SCAN_DISCOVERY._extend_sets(sets, [2, 3], max_sets=0))
        self.assertEqual(sets, [1, 2, 3])

        sets = [1]
        self.assertTrue(SCAN_DISCOVERY._extend_sets(sets, [2, 3], max_sets=2))
        self.assertEqual(sets, [1, 2])

        sets = [1]
        self.assertTrue(SCAN_DISCOVERY._extend_sets(sets, [2], max_sets=1))
        self.assertEqual(sets, [1])

    def test_collect_media_files_via_find_handles_errors_and_filters_extensions(self) -> None:
        root = Path("/tmp/unsorted")

        with patch.object(
            SCAN_DISCOVERY,
            "run_quiet_command",
            return_value=subprocess.CompletedProcess(
                ["find"],
                0,
                stdout="/tmp/unsorted/notes.txt\n/tmp/unsorted/b.MP4\n/tmp/unsorted/a.jpg\n",
                stderr="",
            ),
        ) as run_mock:
            files = SCAN_DISCOVERY.collect_media_files_via_find(root, recursive=False)

        self.assertEqual([path.name for path in files], ["a.jpg", "b.MP4"])
        run_mock.assert_called_once_with(
            ["find", "/tmp/unsorted", "-maxdepth", "1", "-type", "f"]
        )

        with patch.object(SCAN_DISCOVERY, "run_quiet_command", side_effect=OSError):
            self.assertEqual(
                SCAN_DISCOVERY.collect_media_files_via_find(root, recursive=True),
                [],
            )

        with patch.object(
            SCAN_DISCOVERY,
            "run_quiet_command",
            return_value=subprocess.CompletedProcess(["find"], 2, stdout="", stderr="boom"),
        ):
            self.assertEqual(
                SCAN_DISCOVERY.collect_media_files_via_find(root, recursive=True),
                [],
            )

    def test_discover_sets_from_s3_handles_i360_and_generic_sources(self) -> None:
        i360_ctx = MODELS.S3Context(
            bucket="demo",
            prefix="root",
            endpoint_url=None,
            virtual_root=Path("/__s3__/demo/root"),
            temp_root=Path("/tmp"),
            keys=["root/I360/clip.insv"],
            key_set={"root/I360/clip.insv"},
            object_map={},
        )

        i360_sets = SCAN_DISCOVERY.discover_sets_from_s3(i360_ctx, include_sources={"i360"})
        self.assertEqual([media_set.mode for media_set in i360_sets], ["i360-video-set"])
        self.assertEqual(i360_sets[0].set_path, i360_ctx.virtual_root / "I360" / "clip.insv")

        generic_ctx = MODELS.S3Context(
            bucket="demo",
            prefix="root",
            endpoint_url=None,
            virtual_root=Path("/__s3__/demo/root"),
            temp_root=Path("/tmp"),
            keys=[
                "root/Survey/mission/frame_0002.JPG",
                "root/Survey/mission/frame_0001.JPG",
                "root/Survey/readme.txt",
            ],
            key_set={
                "root/Survey/mission/frame_0002.JPG",
                "root/Survey/mission/frame_0001.JPG",
                "root/Survey/readme.txt",
            },
            object_map={},
        )

        generic_sets = SCAN_DISCOVERY.discover_sets_from_s3(
            generic_ctx,
            include_sources={"survey"},
        )
        self.assertEqual([media_set.mode for media_set in generic_sets], ["folder-set"])
        self.assertEqual(
            generic_sets[0].set_path,
            generic_ctx.virtual_root / "Survey" / "mission",
        )
        self.assertEqual(
            [path.name for path in generic_sets[0].media_files],
            ["frame_0001.JPG", "frame_0002.JPG"],
        )

    def test_discover_sets_handles_special_drone_roots_and_generic_walks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            m3m_root = root / "M3M"
            child_dir = m3m_root / "DJI_202603130000_001"
            child_dir.mkdir(parents=True)
            (child_dir / "frame_0001.JPG").write_bytes(b"jpg")
            (child_dir / "flight.mov").write_bytes(b"mov")
            (m3m_root / "loose.JPG").write_bytes(b"jpg")

            sets = SCAN_DISCOVERY.discover_sets(m3m_root, include_sources={"m3m"})

        self.assertEqual(
            [media_set.mode for media_set in sets],
            ["i360-video-set", "folder-set", "folder-set"],
        )
        self.assertEqual(sets[0].set_path.name, "flight.mov")
        self.assertEqual(sets[1].set_path.name, "DJI_202603130000_001")
        self.assertEqual(sets[2].set_path.name, "M3M")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "unsorted"
            generic_dir = root / "Survey" / "mission"
            generic_dir.mkdir(parents=True)
            (generic_dir / "frame_0001.JPG").write_bytes(b"jpg")
            (generic_dir / "notes.txt").write_text("skip", encoding="utf-8")

            sets = SCAN_DISCOVERY.discover_sets(root, include_sources={"survey"})

        self.assertEqual([media_set.mode for media_set in sets], ["folder-set"])
        self.assertEqual(sets[0].set_path.name, "mission")
        self.assertEqual([path.name for path in sets[0].media_files], ["frame_0001.JPG"])


if __name__ == "__main__":
    unittest.main()
