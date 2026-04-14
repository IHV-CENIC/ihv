"""Sorter runtime and orchestration regression tests."""

from __future__ import annotations

import io
import subprocess
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from tests.test_sort_unsorted_media_test_support import (
    GPS_ASSIGNMENT,
    GPS_LOCALIZATION,
    GPS_PARSING,
    MODELS,
    ORCHESTRATION,
    RUNTIME,
    SET_DATE_RESOLUTION,
)


class SortUnsortedMediaOrchestrationTests(unittest.TestCase):
    """Validate sorter runtime and orchestration helpers."""

    def test_resolve_sorter_input_context_resolves_local_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)

            context = RUNTIME.resolve_sorter_input_context(
                str(root),
                s3_endpoint_url=None,
            )

        self.assertEqual(context.unsorted_root, root.resolve())
        self.assertFalse(context.s3_mode)
        self.assertIsNone(context.s3ctx)
        self.assertIsNone(context.temp_dir_ctx)

    def test_resolve_sorter_input_context_builds_s3_context_from_listing(self) -> None:
        objects = [
            {
                "Key": "IHV_UPLOAD/_unsorted/I360/clip.mp4",
                "ETag": '"etag-clip"',
            }
        ]

        with patch.object(RUNTIME, "list_s3_objects", return_value=objects):
            context = RUNTIME.resolve_sorter_input_context(
                "s3://ihv-cenic/IHV_UPLOAD/_unsorted",
                s3_endpoint_url="https://s3-west.example.test",
            )

        self.assertTrue(context.s3_mode)
        self.assertEqual(context.unsorted_root, Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"))
        self.assertIsNotNone(context.s3ctx)
        assert context.s3ctx is not None
        self.assertEqual(context.s3ctx.bucket, "ihv-cenic")
        self.assertEqual(context.s3ctx.prefix, "IHV_UPLOAD/_unsorted")
        self.assertEqual(context.s3ctx.endpoint_url, "https://s3-west.example.test")
        self.assertEqual(context.s3ctx.keys, ["IHV_UPLOAD/_unsorted/I360/clip.mp4"])
        self.assertEqual(
            context.s3ctx.object_map["IHV_UPLOAD/_unsorted/I360/clip.mp4"]["ETag"],
            '"etag-clip"',
        )
        assert context.temp_dir_ctx is not None
        context.temp_dir_ctx.cleanup()

    def test_validate_sorter_paths_rejects_missing_local_root_and_kml_dir(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            existing_unsorted = root / "unsorted"
            existing_unsorted.mkdir()
            existing_kml = root / "kml"
            existing_kml.mkdir()

            with self.assertRaisesRegex(SystemExit, "Unsorted root not found"):
                RUNTIME.validate_sorter_paths(
                    unsorted_root=root / "missing-unsorted",
                    kml_dir=existing_kml,
                    s3_mode=False,
                )

            with self.assertRaisesRegex(SystemExit, "KML dir not found"):
                RUNTIME.validate_sorter_paths(
                    unsorted_root=existing_unsorted,
                    kml_dir=root / "missing-kml",
                    s3_mode=False,
                )

    def test_resolve_exiftool_runtime_handles_missing_and_disabled_modes(self) -> None:
        with (
            patch.object(RUNTIME, "shutil_which", return_value=None),
            patch.object(RUNTIME.Path, "is_file", return_value=False),
            patch.object(RUNTIME.sys, "stderr", new_callable=io.StringIO) as stderr,
        ):
            runtime = RUNTIME.resolve_exiftool_runtime(
                None,
                disable_exiftool=False,
            )

        self.assertIsNone(runtime.path)
        self.assertFalse(runtime.enabled)
        self.assertIn("WARN: exiftool not available in PATH", stderr.getvalue())

        enabled_runtime = RUNTIME.resolve_exiftool_runtime(
            "/tmp/exiftool",
            disable_exiftool=False,
        )
        self.assertEqual(enabled_runtime.path, "/tmp/exiftool")
        self.assertTrue(enabled_runtime.enabled)

        with patch.object(RUNTIME.sys, "stderr", new_callable=io.StringIO) as stderr:
            disabled_runtime = RUNTIME.resolve_exiftool_runtime(
                "/tmp/exiftool",
                disable_exiftool=True,
            )

        self.assertEqual(disabled_runtime.path, "/tmp/exiftool")
        self.assertFalse(disabled_runtime.enabled)
        self.assertIn("INFO: embedded metadata disabled via --no-exiftool", stderr.getvalue())

    def test_exiftool_points_uses_shared_runner_for_video_streams(self) -> None:
        proc = subprocess.CompletedProcess(
            ["exiftool"],
            0,
            stdout="0,0\n38.1,-122.5\ninvalid\n38.2,-122.6\n",
            stderr="",
        )

        with patch.object(GPS_PARSING, "run_quiet_command", return_value=proc) as run_mock:
            points = GPS_PARSING.exiftool_points(
                "exiftool",
                Path("/tmp/clip.mov"),
                sample_every=1,
                max_points=2,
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
                "/tmp/clip.mov",
            ]
        )

    def test_media_files_for_analysis_respects_max_files_per_set(self) -> None:
        media_set = MODELS.MediaSet(
            source="M3M",
            mode="folder-set",
            set_path=Path("/__tmp__/M3M/DJI_202603130000_001"),
            media_files=[
                Path("/__tmp__/M3M/DJI_202603130000_001/one.jpg"),
                Path("/__tmp__/M3M/DJI_202603130000_001/two.jpg"),
                Path("/__tmp__/M3M/DJI_202603130000_001/three.jpg"),
            ],
        )

        self.assertEqual(
            ORCHESTRATION.media_files_for_analysis(media_set, max_files_per_set=0),
            media_set.media_files,
        )
        self.assertEqual(
            ORCHESTRATION.media_files_for_analysis(media_set, max_files_per_set=2),
            media_set.media_files[:2],
        )

    def test_assign_media_file_to_block_localizes_s3_media_before_assignment(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            media_file = temp_root / "clip.mp4"
            media_file.write_text("clip", encoding="utf-8")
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
            localized_media = temp_root / "localized.mp4"
            assignment = object()

            with (
                patch.object(
                    GPS_ASSIGNMENT.LOCALIZATION,
                    "ensure_s3_media_local",
                    return_value=nullcontext(localized_media),
                ) as ensure_local,
                patch.object(
                    GPS_ASSIGNMENT,
                    "assign_file_to_block",
                    return_value=assignment,
                ) as assign_file_to_block,
            ):
                result = GPS_ASSIGNMENT.assign_media_file_to_block(
                    media_file,
                    s3ctx=s3ctx,
                    block_polygons={},
                    use_exiftool=False,
                    exiftool_cmd="exiftool",
                    sample_every=1,
                    max_points=0,
                    block_bounds=None,
                )

            self.assertIs(result, assignment)
            ensure_local.assert_called_once_with(s3ctx, media_file)
            assign_file_to_block.assert_called_once_with(
                localized_media,
                {},
                use_exiftool=False,
                exiftool_cmd="exiftool",
                sample_every=1,
                max_points=0,
                block_bounds=None,
            )

    def test_assign_media_file_to_block_skips_localization_for_local_media(self) -> None:
        media_file = Path("/__tmp__/clip.mp4")
        assignment = object()

        with (
            patch.object(
                GPS_ASSIGNMENT.LOCALIZATION,
                "ensure_s3_media_local",
                side_effect=AssertionError("should not localize local media"),
            ),
            patch.object(
                GPS_ASSIGNMENT,
                "assign_file_to_block",
                return_value=assignment,
            ) as assign_file_to_block,
        ):
            result = GPS_ASSIGNMENT.assign_media_file_to_block(
                media_file,
                s3ctx=None,
                block_polygons={},
                use_exiftool=False,
                exiftool_cmd="exiftool",
                sample_every=1,
                max_points=0,
                block_bounds=None,
            )

        self.assertIs(result, assignment)
        assign_file_to_block.assert_called_once_with(
            media_file,
            {},
            use_exiftool=False,
            exiftool_cmd="exiftool",
            sample_every=1,
            max_points=0,
            block_bounds=None,
        )

    def test_load_folder_sidecar_points_dispatches_on_s3_context(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            media_set = MODELS.MediaSet(
                source="M3M",
                mode="folder-set",
                set_path=temp_root / "M3M" / "set",
                media_files=[],
            )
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

            with (
                patch.object(
                    GPS_ASSIGNMENT.LOCALIZATION,
                    "parse_folder_sidecar_points_s3",
                    return_value=[(-122.6, 38.2)],
                ) as parse_s3,
                patch.object(
                    GPS_ASSIGNMENT,
                    "parse_folder_sidecar_points",
                    return_value=[(-121.0, 37.0)],
                ) as parse_local,
            ):
                self.assertEqual(
                    GPS_ASSIGNMENT.load_folder_sidecar_points(media_set, s3ctx=s3ctx),
                    [(-122.6, 38.2)],
                )
                self.assertEqual(
                    GPS_ASSIGNMENT.load_folder_sidecar_points(media_set, s3ctx=None),
                    [(-121.0, 37.0)],
                )

            parse_s3.assert_called_once_with(s3ctx, media_set.set_path)
            parse_local.assert_called_once_with(media_set.set_path)

    def test_process_media_set_for_report_trims_assignments_and_updates_progress(self) -> None:
        unsorted_root = Path("/__tmp__")
        media_set = MODELS.MediaSet(
            source="M3M",
            mode="folder-set",
            set_path=unsorted_root / "M3M" / "DJI_202603130000_001",
            media_files=[
                unsorted_root / "M3M" / "DJI_202603130000_001" / "one.jpg",
                unsorted_root / "M3M" / "DJI_202603130000_001" / "two.jpg",
            ],
        )
        progress = ORCHESTRATION.SorterProgressTracker(
            progress_path=Path("/__tmp__/progress.json"),
            unsorted_root=unsorted_root,
            run_date="2026-03-13",
            source={"mode": "filesystem", "path": str(unsorted_root)},
            report_text_path=Path("/__tmp__/SORTED_2026-03-13.txt"),
            json_report_path=Path("/__tmp__/unsorted_media_report.json"),
        )
        progress.total_sets = 2
        set_date_info = SET_DATE_RESOLUTION.SetDateInfo(
            created_date="2026-03-13",
            resolved_via="filename",
            metadata_date=None,
            metadata_source=None,
            metadata_file=None,
            filename_date="2026-03-13",
            filename_source="one.jpg",
            filename_file="one.jpg",
            last_modified_date=None,
            last_modified_source=None,
            last_modified_file=None,
            discrepancy_note=None,
        )
        set_record = {"set": "M3M/DJI_202603130000_001"}

        with (
            patch.object(progress, "write") as progress_write,
            patch.object(
                GPS_ASSIGNMENT,
                "assign_media_set",
                return_value=[],
            ) as assign_media_set,
            patch.object(
                ORCHESTRATION,
                "build_set_date_info",
                return_value=set_date_info,
            ) as build_set_date_info,
            patch.object(
                ORCHESTRATION.SET_REPORTS,
                "build_set_report_record",
                return_value=set_record,
            ) as build_set_report_record,
            patch.object(
                ORCHESTRATION.REPORTING,
                "append_report_set",
            ) as append_report_set,
        ):
            result = ORCHESTRATION.process_media_set_for_report(
                media_set,
                unsorted_root=unsorted_root,
                report_text_path=Path("/__tmp__/SORTED_2026-03-13.txt"),
                fallback_date="2026-03-13",
                max_files_per_set=1,
                s3ctx=None,
                block_polygons={},
                use_exiftool=False,
                exiftool_cmd="exiftool",
                sample_every=1,
                max_points=0,
                block_bounds=None,
                folder_density=10,
                force_sidecar_and_metadata=False,
                inventory={},
                media_metadata={},
                block_order=None,
                progress=progress,
            )

        self.assertEqual(result, set_record)
        self.assertEqual(progress.current_set, "M3M/DJI_202603130000_001")
        self.assertIsNone(progress.current_file)
        self.assertEqual(progress.processed_sets, 1)
        self.assertEqual(
            assign_media_set.call_args.kwargs["media_files"],
            media_set.media_files[:1],
        )
        self.assertEqual(build_set_date_info.call_args.args[0], media_set)
        self.assertEqual(build_set_date_info.call_args.args[1], "2026-03-13")
        self.assertEqual(build_set_report_record.call_args.args[1], media_set)
        append_report_set.assert_called_once_with(
            Path("/__tmp__/SORTED_2026-03-13.txt"),
            set_record,
        )
        self.assertEqual(progress_write.call_args_list[0].kwargs["phase"], "processing_set")
        self.assertEqual(progress_write.call_args_list[1].kwargs["phase"], "processing_sets")

    def test_process_discovered_sets_returns_records_in_order(self) -> None:
        unsorted_root = Path("/__tmp__")
        discovered_sets = [
            MODELS.MediaSet(
                source="I360",
                mode="i360-video-set",
                set_path=unsorted_root / "I360" / "one.mp4",
                media_files=[unsorted_root / "I360" / "one.mp4"],
            ),
            MODELS.MediaSet(
                source="I360",
                mode="i360-video-set",
                set_path=unsorted_root / "I360" / "two.mp4",
                media_files=[unsorted_root / "I360" / "two.mp4"],
            ),
        ]
        progress = ORCHESTRATION.SorterProgressTracker(
            progress_path=Path("/__tmp__/progress.json"),
            unsorted_root=unsorted_root,
            run_date="2026-03-13",
            source={"mode": "filesystem", "path": str(unsorted_root)},
            report_text_path=Path("/__tmp__/SORTED_2026-03-13.txt"),
            json_report_path=Path("/__tmp__/unsorted_media_report.json"),
        )
        progress.total_sets = 2

        with (
            patch.object(progress, "write") as progress_write,
            patch.object(
                ORCHESTRATION,
                "process_media_set_for_report",
                side_effect=[{"set": "one"}, {"set": "two"}],
            ) as process_media_set_for_report,
        ):
            result = ORCHESTRATION.process_discovered_sets(
                discovered_sets,
                unsorted_root=unsorted_root,
                report_text_path=Path("/__tmp__/SORTED_2026-03-13.txt"),
                fallback_date="2026-03-13",
                max_files_per_set=0,
                s3ctx=None,
                block_polygons={},
                use_exiftool=False,
                exiftool_cmd="exiftool",
                sample_every=1,
                max_points=0,
                block_bounds=None,
                folder_density=10,
                force_sidecar_and_metadata=False,
                inventory={},
                media_metadata={},
                block_order=None,
                progress=progress,
            )

        self.assertEqual(result, [{"set": "one"}, {"set": "two"}])
        self.assertEqual(process_media_set_for_report.call_count, 2)
        self.assertEqual(progress_write.call_args_list[0].kwargs["phase"], "processing_sets")
        self.assertEqual(
            progress_write.call_args_list[0].kwargs["message"],
            "discovered 2 sets",
        )

    def test_resolve_sorter_sources_defaults_and_normalizes(self) -> None:
        self.assertEqual(
            RUNTIME.resolve_sorter_sources([" M3M ", "", "I360"]),
            {"m3m", "i360"},
        )
        self.assertEqual(
            RUNTIME.resolve_sorter_sources([]),
            {"i360", "m3m", "mini"},
        )

    def test_load_block_context_builds_bounds_and_order(self) -> None:
        polygons = {
            "N": [[(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)]],
            "P": [[(2.0, 0.0), (2.0, 1.0), (3.0, 1.0), (3.0, 0.0)]],
        }

        with patch.object(GPS_PARSING, "parse_kml_polygons", return_value=polygons):
            block_polygons, block_bounds, block_order = ORCHESTRATION.load_block_context(
                Path("/__tmp__/kml")
            )

        self.assertEqual(block_polygons, polygons)
        self.assertEqual(block_bounds["N"], [(0.0, 1.0, 0.0, 1.0)])
        self.assertEqual(block_bounds["P"], [(2.0, 3.0, 0.0, 1.0)])
        self.assertEqual(block_order, {"N": 0, "P": 1})

    def test_load_block_context_rejects_empty_kml_results(self) -> None:
        with patch.object(GPS_PARSING, "parse_kml_polygons", return_value={}):
            with self.assertRaisesRegex(SystemExit, "No usable KML polygons found"):
                ORCHESTRATION.load_block_context(Path("/__tmp__/kml"))

    def test_prepare_sorter_inventory_reuses_previous_inventory_and_cache(self) -> None:
        previous_report = {"inventory": {"old": {"path": "old"}}}
        inventory = {"current": {"path": "current"}}
        media_metadata = {"etag": {"created_date": "2026-03-13"}}
        tree: dict[str, object] = {"children": []}
        changes: dict[str, list[dict[str, object]]] = {
            "added": [],
            "changed": [],
            "deleted": [],
        }

        with (
            patch.object(
                ORCHESTRATION.SCAN_INVENTORY,
                "build_local_inventory",
                return_value=inventory,
            ) as build_local,
            patch.object(
                ORCHESTRATION,
                "load_media_metadata_cache",
                return_value=media_metadata,
            ) as load_media_metadata_cache,
            patch.object(
                ORCHESTRATION.SCAN_INVENTORY,
                "build_inventory_tree",
                return_value=tree,
            ) as build_tree,
            patch.object(
                ORCHESTRATION.SCAN_INVENTORY,
                "diff_inventory",
                return_value=changes,
            ) as diff_inventory,
        ):
            result = ORCHESTRATION.prepare_sorter_inventory(
                Path("/__tmp__/unsorted"),
                previous_report=previous_report,
                s3ctx=None,
            )

        self.assertEqual(result, (inventory, media_metadata, tree, changes))
        build_local.assert_called_once_with(
            Path("/__tmp__/unsorted"),
            iso_utc_from_mtime=ORCHESTRATION.RUNTIME.iso_utc_from_mtime,
        )
        load_media_metadata_cache.assert_called_once_with(
            previous_report,
            inventory,
            None,
            s3_key_from_rel=GPS_LOCALIZATION.s3_key_from_rel,
        )
        build_tree.assert_called_once_with(inventory)
        diff_inventory.assert_called_once_with(previous_report["inventory"], inventory)

    def test_discover_sorter_media_sets_normalizes_requested_sources(self) -> None:
        with patch.object(
            ORCHESTRATION,
            "discover_media_sets_for_source",
            return_value=[],
        ) as discover_media_sets_for_source:
            ORCHESTRATION.discover_sorter_media_sets(
                Path("/__tmp__/unsorted"),
                max_sets=3,
                source_args=[" M3M ", "I360"],
                s3ctx=None,
            )

        self.assertEqual(
            discover_media_sets_for_source.call_args.kwargs["include_sources"],
            {"m3m", "i360"},
        )
        self.assertEqual(discover_media_sets_for_source.call_args.kwargs["max_sets"], 3)

    def test_assign_folder_files_from_sidecar_routes_each_file_directly(self) -> None:
        media_files = [
            Path("/tmp/frame_0001.jpg"),
            Path("/tmp/frame_0002.jpg"),
            Path("/tmp/frame_0003.jpg"),
            Path("/tmp/frame_0004.jpg"),
        ]
        block_polygons = {
            "A": [[(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)]],
            "B": [[(2.0, 0.0), (2.0, 1.0), (3.0, 1.0), (3.0, 0.0)]],
        }

        assignments = GPS_ASSIGNMENT.assign_folder_files_from_sidecar(
            media_files,
            [
                (0.5, 0.5),
                (2.5, 0.5),
                (0.5, 0.5),
                (2.5, 0.5),
            ],
            block_polygons,
            block_bounds=GPS_PARSING.build_block_bounds(block_polygons),
        )

        self.assertEqual(
            [assignment.dominant_block for assignment in assignments],
            ["A", "B", "A", "B"],
        )
        self.assertEqual(
            [assignment.point_count for assignment in assignments],
            [1, 1, 1, 1],
        )

    def test_gps_parsing_dispatches_supported_sidecar_formats(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            gpx_path = root / "track.gpx"
            gpx_path.write_text(
                "<gpx><trk><trkseg>"
                '<trkpt lat="38.1" lon="-122.5" />'
                '<trkpt lat="bad" lon="-122.6" />'
                "</trkseg></trk></gpx>",
                encoding="utf-8",
            )
            csv_path = root / "track.csv"
            csv_path.write_text(
                "Latitude,Longitude\n38.2,-122.6\ninvalid,-122.7\n",
                encoding="utf-8",
            )
            srt_path = root / "track.srt"
            srt_path.write_text(
                "1\n00:00:00,000 --> 00:00:01,000\n"
                "latitude: 38.3 longitude: -122.7\n"
                "2\n00:00:01,000 --> 00:00:02,000\n"
                "38.4, -122.8\n",
                encoding="utf-8",
            )
            media_path = root / "clip.mp4"
            media_path.write_text("video", encoding="utf-8")
            (root / "clip.gpx").write_text(
                '<gpx><trk><trkseg><trkpt lat="38.5" lon="-122.9" /></trkseg></trk></gpx>',
                encoding="utf-8",
            )
            (root / "clip.csv").write_text(
                "lat,lon\n38.6,-123.0\n",
                encoding="utf-8",
            )

            self.assertEqual(
                GPS_PARSING.parse_points_file(gpx_path),
                [(-122.5, 38.1)],
            )
            self.assertEqual(
                GPS_PARSING.parse_points_file(csv_path),
                [(-122.6, 38.2)],
            )
            self.assertEqual(
                GPS_PARSING.parse_points_file(srt_path),
                [(-122.7, 38.3), (-122.8, 38.4)],
            )
            self.assertEqual(GPS_PARSING.parse_points_file(root / "track.txt"), [])
            self.assertEqual(
                GPS_PARSING.extract_sidecar_points(media_path),
                [(-122.9, 38.5), (-123.0, 38.6)],
            )

    def test_parse_folder_sidecar_points_prefers_ranked_candidate_names(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            folder = root / "M3M" / "set"
            folder.mkdir(parents=True)
            (folder / "track.csv").write_text("lat,lon\n38.2,-122.6\n", encoding="utf-8")
            (folder / "a.csv").write_text("lat,lon\n38.1,-122.5\n", encoding="utf-8")
            (folder / "notes.srt").write_text("garbage\n", encoding="utf-8")
            seen_candidates: list[Path] = []
            original_parse_points_file = GPS_PARSING.parse_points_file

            def recording_parse_points_file(path: Path) -> list[tuple[float, float]]:
                seen_candidates.append(path)
                return original_parse_points_file(path)

            with patch.object(
                GPS_PARSING,
                "parse_points_file",
                side_effect=recording_parse_points_file,
            ):
                points = GPS_PARSING.parse_folder_sidecar_points(folder)

            self.assertEqual(points, [(-122.6, 38.2)])
            self.assertEqual(
                [path.name for path in seen_candidates],
                ["track.csv"],
            )

    def test_parse_folder_sidecar_points_accepts_precomputed_candidates(self) -> None:
        seen_candidates: list[str] = []

        def fake_parse_candidate(candidate: str) -> list[tuple[float, float]]:
            seen_candidates.append(candidate)
            if candidate == "track.csv":
                return [(-122.6, 38.2)]
            return []

        points = GPS_PARSING.parse_folder_sidecar_points(
            Path("/__virtual__/M3M/set"),
            candidates=["notes.srt", "a.csv", "track.csv"],
            parse_candidate=fake_parse_candidate,
        )

        self.assertEqual(points, [(-122.6, 38.2)])
        self.assertEqual(seen_candidates, ["track.csv"])


if __name__ == "__main__":
    unittest.main()
