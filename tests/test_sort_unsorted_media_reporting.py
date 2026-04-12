"""Tests for persistent unsorted-media reporting helpers."""

from __future__ import annotations

import datetime as dt
import io
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from tests.ihv_test_support import load_module_from_path, repo_path

REPO_ROOT = repo_path()
MODULE_PATH = REPO_ROOT / "scripts" / "sort_unsorted_media_by_block.py"
if not MODULE_PATH.exists():
    MODULE_PATH = REPO_ROOT / "tmp" / "sort_unsorted_media_by_block.py"
KML_DIR = REPO_ROOT / "GIS" / "BLOCKS"
if not KML_DIR.exists():
    KML_DIR = REPO_ROOT / "GIS" / "_archive" / "BLOCKS"
SET_DATES_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "set_dates.py"
MODELS_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "models.py"
REPORTING_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "reporting.py"
SCAN_DISCOVERY_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "scan_discovery.py"
SCAN_INVENTORY_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "scan_inventory.py"
SET_REPORTS_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "set_reports.py"
SORTER = load_module_from_path("sort_unsorted_media_by_block", MODULE_PATH)
GPS_ASSIGNMENT = SORTER.GPS_ASSIGNMENT
GPS_LOCALIZATION = SORTER.GPS_LOCALIZATION
GPS_PARSING = SORTER.GPS_PARSING
RUNTIME = SORTER.RUNTIME
SET_DATES = load_module_from_path("ihv_sorter_set_dates", SET_DATES_PATH)
MODELS = load_module_from_path("ihv_sorter_models", MODELS_PATH)
REPORTING = load_module_from_path("ihv_sorter_reporting", REPORTING_PATH)
SCAN_DISCOVERY = load_module_from_path(
    "ihv_sorter_scan_discovery",
    SCAN_DISCOVERY_PATH,
)
SCAN_INVENTORY = load_module_from_path(
    "ihv_sorter_scan_inventory",
    SCAN_INVENTORY_PATH,
)
SET_REPORTS = load_module_from_path("ihv_sorter_set_reports", SET_REPORTS_PATH)


class SortUnsortedMediaReportingTests(unittest.TestCase):
    """Validate persistent report helpers without requiring live S3 access."""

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
            SORTER.media_files_for_analysis(media_set, max_files_per_set=0),
            media_set.media_files,
        )
        self.assertEqual(
            SORTER.media_files_for_analysis(media_set, max_files_per_set=2),
            media_set.media_files[:2],
        )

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
        progress = SORTER.SorterProgressTracker(
            progress_path=Path("/__tmp__/progress.json"),
            unsorted_root=unsorted_root,
            run_date="2026-03-13",
            source={"mode": "filesystem", "path": str(unsorted_root)},
            report_text_path=Path("/__tmp__/SORTED_2026-03-13.txt"),
            json_report_path=Path("/__tmp__/unsorted_media_report.json"),
        )
        progress.total_sets = 2
        set_date_info = SET_DATES.SetDateInfo(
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
                SORTER,
                "build_set_date_info",
                return_value=set_date_info,
            ) as build_set_date_info,
            patch.object(
                SORTER.SET_REPORTS,
                "build_set_report_record",
                return_value=set_record,
            ) as build_set_report_record,
            patch.object(SORTER.REPORTING, "append_report_set") as append_report_set,
        ):
            result = SORTER.process_media_set_for_report(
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
        progress = SORTER.SorterProgressTracker(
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
                SORTER,
                "process_media_set_for_report",
                side_effect=[{"set": "one"}, {"set": "two"}],
            ) as process_media_set_for_report,
        ):
            result = SORTER.process_discovered_sets(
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
            block_polygons, block_bounds, block_order = SORTER.load_block_context(
                Path("/__tmp__/kml")
            )

        self.assertEqual(block_polygons, polygons)
        self.assertEqual(block_bounds["N"], [(0.0, 1.0, 0.0, 1.0)])
        self.assertEqual(block_bounds["P"], [(2.0, 3.0, 0.0, 1.0)])
        self.assertEqual(block_order, {"N": 0, "P": 1})

    def test_load_block_context_rejects_empty_kml_results(self) -> None:
        with patch.object(GPS_PARSING, "parse_kml_polygons", return_value={}):
            with self.assertRaisesRegex(SystemExit, "No usable KML polygons found"):
                SORTER.load_block_context(Path("/__tmp__/kml"))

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
                SORTER.SCAN_INVENTORY,
                "build_local_inventory",
                return_value=inventory,
            ) as build_local,
            patch.object(
                SORTER,
                "load_media_metadata_cache",
                return_value=media_metadata,
            ) as load_media_metadata_cache,
            patch.object(
                SORTER.SCAN_INVENTORY,
                "build_inventory_tree",
                return_value=tree,
            ) as build_tree,
            patch.object(
                SORTER.SCAN_INVENTORY,
                "diff_inventory",
                return_value=changes,
            ) as diff_inventory,
        ):
            result = SORTER.prepare_sorter_inventory(
                Path("/__tmp__/unsorted"),
                previous_report=previous_report,
                s3ctx=None,
            )

        self.assertEqual(result, (inventory, media_metadata, tree, changes))
        build_local.assert_called_once_with(
            Path("/__tmp__/unsorted"),
            iso_utc_from_mtime=RUNTIME.iso_utc_from_mtime,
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
            SORTER,
            "discover_media_sets_for_source",
            return_value=[],
        ) as discover_media_sets_for_source:
            SORTER.discover_sorter_media_sets(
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

    def test_resolve_created_date_candidate_prefers_expected_evidence_order(self) -> None:
        filename_candidate = SET_DATES.SetDateCandidate(
            date=dt.date(2026, 3, 13),
            media_file=Path("/tmp/from-name.jpg"),
            source="filename",
        )
        last_modified_candidate = SET_DATES.SetDateCandidate(
            date=dt.date(2026, 3, 14),
            media_file=Path("/tmp/from-mtime.jpg"),
            source="S3 LastModified",
        )
        metadata_candidate = SET_DATES.SetDateCandidate(
            date=dt.date(2026, 3, 15),
            media_file=Path("/tmp/from-meta.jpg"),
            source="DateTimeOriginal",
        )

        created_date, resolved_via, created_file = SET_DATES.resolve_created_date_candidate(
            "2026-03-20",
            filename_candidate=filename_candidate,
            last_modified_candidate=last_modified_candidate,
            metadata_candidate=metadata_candidate,
            metadata_from_cache=True,
        )
        self.assertEqual(created_date.isoformat(), "2026-03-13")
        self.assertEqual(resolved_via, "filename")
        self.assertEqual(created_file, Path("/tmp/from-name.jpg"))

        created_date, resolved_via, created_file = SET_DATES.resolve_created_date_candidate(
            "2026-03-20",
            filename_candidate=None,
            last_modified_candidate=last_modified_candidate,
            metadata_candidate=metadata_candidate,
            metadata_from_cache=True,
        )
        self.assertEqual(created_date.isoformat(), "2026-03-14")
        self.assertEqual(resolved_via, "S3 LastModified")
        self.assertEqual(created_file, Path("/tmp/from-mtime.jpg"))

        created_date, resolved_via, created_file = SET_DATES.resolve_created_date_candidate(
            "2026-03-20",
            filename_candidate=None,
            last_modified_candidate=None,
            metadata_candidate=metadata_candidate,
            metadata_from_cache=True,
        )
        self.assertEqual(created_date.isoformat(), "2026-03-15")
        self.assertEqual(resolved_via, "embedded metadata cache")
        self.assertEqual(created_file, Path("/tmp/from-meta.jpg"))

    def test_build_set_date_info_prefers_filename_and_reuses_cached_metadata(self) -> None:
        s3ctx = MODELS.S3Context(
            bucket="ihv-cenic",
            prefix="IHV_UPLOAD/_unsorted",
            endpoint_url=None,
            virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
            temp_root=Path("/__tmp__"),
            keys=[
                "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG"
            ],
            key_set={
                "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG"
            },
            object_map={},
        )
        media_set = MODELS.MediaSet(
            source="M3M",
            mode="folder-set",
            set_path=s3ctx.virtual_root / "M3M" / "DJI_202603130000_001",
            media_files=[
                s3ctx.virtual_root
                / "M3M"
                / "DJI_202603130000_001"
                / "DJI_20260313000000_0001_D.JPG"
            ],
        )
        inventory = {
            "M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG": (
                SCAN_INVENTORY.normalize_inventory_entry(
                    {
                        "path": "M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG",
                        "type": "file",
                        "size": 42,
                        "modified": "2026-03-18T00:00:00+00:00",
                        "etag": "etag-1",
                    }
                )
            )
        }
        cache_key = (
            "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/"
            "DJI_20260313000000_0001_D.JPG#etag-1"
        )
        media_metadata = {
            cache_key: {
                "metadata_date": "2026-03-16",
                "metadata_source": "DateTimeOriginal",
            }
        }

        with patch.object(
            GPS_LOCALIZATION,
            "ensure_s3_media_local",
            side_effect=AssertionError("should not download cached set-date metadata"),
        ):
            info = SET_DATES.build_set_date_info(
                media_set,
                "2026-03-20",
                s3ctx.virtual_root,
                inventory,
                media_metadata,
                s3ctx=s3ctx,
                use_exiftool=True,
                exiftool_cmd="exiftool",
                s3_key_from_rel=GPS_LOCALIZATION.s3_key_from_rel,
                ensure_s3_media_local=GPS_LOCALIZATION.ensure_s3_media_local,
            )

        self.assertEqual(info.created_date, "2026-03-13")
        self.assertEqual(info.resolved_via, "filename")
        self.assertEqual(info.metadata_date, "2026-03-16")
        self.assertEqual(info.filename_date, "2026-03-13")
        self.assertEqual(info.metadata_source, "DateTimeOriginal")
        self.assertEqual(info.last_modified_date, "2026-03-18")
        self.assertIn("differ by 3 days", info.discrepancy_note or "")
        self.assertEqual(media_metadata[cache_key]["created_date"], "2026-03-13")
        self.assertEqual(media_metadata[cache_key]["resolved_via"], "filename")

    def test_build_set_date_info_prefers_s3_last_modified_without_download(self) -> None:
        s3ctx = MODELS.S3Context(
            bucket="ihv-cenic",
            prefix="IHV_UPLOAD/_unsorted",
            endpoint_url=None,
            virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
            temp_root=Path("/__tmp__"),
            keys=["IHV_UPLOAD/_unsorted/I360/clip.mp4"],
            key_set={"IHV_UPLOAD/_unsorted/I360/clip.mp4"},
            object_map={},
        )
        media_set = MODELS.MediaSet(
            source="I360",
            mode="i360-video-set",
            set_path=s3ctx.virtual_root / "I360" / "clip.mp4",
            media_files=[s3ctx.virtual_root / "I360" / "clip.mp4"],
        )
        inventory = {
            "I360/clip.mp4": SCAN_INVENTORY.normalize_inventory_entry(
                {
                    "path": "I360/clip.mp4",
                    "type": "file",
                    "size": 1024,
                    "modified": "2026-03-14T12:34:56+00:00",
                    "etag": "etag-clip",
                }
            )
        }
        media_metadata: dict[str, dict[str, str]] = {}

        with patch.object(
            GPS_LOCALIZATION,
            "ensure_s3_media_local",
            side_effect=AssertionError("should not download when S3 LastModified is enough"),
        ):
            info = SET_DATES.build_set_date_info(
                media_set,
                "2026-03-20",
                s3ctx.virtual_root,
                inventory,
                media_metadata,
                s3ctx=s3ctx,
                use_exiftool=True,
                exiftool_cmd="exiftool",
                s3_key_from_rel=GPS_LOCALIZATION.s3_key_from_rel,
                ensure_s3_media_local=GPS_LOCALIZATION.ensure_s3_media_local,
            )

        cache_key = "IHV_UPLOAD/_unsorted/I360/clip.mp4#etag-clip"
        self.assertEqual(info.created_date, "2026-03-14")
        self.assertEqual(info.resolved_via, "S3 LastModified")
        self.assertIsNone(info.filename_date)
        self.assertIsNone(info.metadata_date)
        self.assertEqual(media_metadata[cache_key]["last_modified_date"], "2026-03-14")
        self.assertEqual(media_metadata[cache_key]["created_date"], "2026-03-14")

    def test_diff_inventory_detects_added_changed_deleted(self) -> None:
        previous_inventory = {
            "A": {
                "path": "A",
                "type": "directory",
                "size": None,
                "modified": None,
                "etag": None,
            },
            "A/old.txt": {
                "path": "A/old.txt",
                "type": "file",
                "size": 10,
                "modified": "2026-03-12T00:00:00+00:00",
                "etag": None,
            },
            "deleted.txt": {
                "path": "deleted.txt",
                "type": "file",
                "size": 5,
                "modified": "2026-03-12T00:00:00+00:00",
                "etag": None,
            },
        }
        current_inventory = {
            "A": SCAN_INVENTORY.normalize_inventory_entry(
                {
                    "path": "A",
                    "type": "directory",
                    "size": None,
                    "modified": None,
                    "etag": None,
                }
            ),
            "A/old.txt": SCAN_INVENTORY.normalize_inventory_entry(
                {
                    "path": "A/old.txt",
                    "type": "file",
                    "size": 12,
                    "modified": "2026-03-13T00:00:00+00:00",
                    "etag": None,
                }
            ),
            "A/new.txt": SCAN_INVENTORY.normalize_inventory_entry(
                {
                    "path": "A/new.txt",
                    "type": "file",
                    "size": 3,
                    "modified": "2026-03-13T00:00:00+00:00",
                    "etag": None,
                }
            ),
        }

        changes = SCAN_INVENTORY.diff_inventory(previous_inventory, current_inventory)

        self.assertEqual([item["path"] for item in changes["added"]], ["A/new.txt"])
        self.assertEqual([item["path"] for item in changes["changed"]], ["A/old.txt"])
        self.assertEqual([item["path"] for item in changes["deleted"]], ["deleted.txt"])
        self.assertIn(
            "size: 10 -> 12",
            SCAN_INVENTORY.describe_inventory_change(changes["changed"][0]),
        )

    def test_inventory_tree_contains_directory_and_file_nodes(self) -> None:
        inventory = {
            "M3M": SCAN_INVENTORY.normalize_inventory_entry(
                {
                    "path": "M3M",
                    "type": "directory",
                    "size": None,
                    "modified": None,
                    "etag": None,
                }
            ),
            "M3M/set1": SCAN_INVENTORY.normalize_inventory_entry(
                {
                    "path": "M3M/set1",
                    "type": "directory",
                    "size": None,
                    "modified": None,
                    "etag": None,
                }
            ),
            "M3M/set1/file.jpg": SCAN_INVENTORY.normalize_inventory_entry(
                {
                    "path": "M3M/set1/file.jpg",
                    "type": "file",
                    "size": 42,
                    "modified": "2026-03-13T00:00:00+00:00",
                    "etag": None,
                }
            ),
        }

        tree = SCAN_INVENTORY.build_inventory_tree(inventory)

        self.assertEqual(tree["type"], "directory")
        self.assertEqual(tree["children"][0]["name"], "M3M")
        self.assertEqual(tree["children"][0]["children"][0]["name"], "set1")
        self.assertEqual(
            tree["children"][0]["children"][0]["children"][0]["name"],
            "file.jpg",
        )

    def test_change_summary_writes_detail_lines(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "SORTED_2026-03-13.txt"
            REPORTING.write_report_header(
                report_path,
                Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
                None,
            )
            REPORTING.append_change_summary(
                report_path,
                {
                    "added": [{"path": "A/new.txt", "type": "file", "current": {}}],
                    "changed": [
                        {
                            "path": "A/old.txt",
                            "type": "file",
                            "previous": {"size": 10, "modified": None, "etag": None},
                            "current": {"size": 12, "modified": None, "etag": None},
                        }
                    ],
                    "deleted": [{"path": "deleted.txt", "type": "file", "previous": {}}],
                },
                "2026-03-12T00:00:00+00:00",
                ["Filename date 2026-03-10 and metadata date 2026-03-13 differ by 3 days"],
            )

            text = report_path.read_text(encoding="utf-8")

        self.assertIn("Changes since last scan:", text)
        self.assertIn("Added entries: 1", text)
        self.assertIn("Changed entries: 1", text)
        self.assertIn("Deleted entries: 1", text)
        self.assertIn("Discrepancies from this scan:", text)
        self.assertIn("metadata date 2026-03-13 differ by 3 days", text)
        self.assertNotIn("Added entries detail:", text)
        self.assertNotIn("Deleted entries detail:", text)

    def test_folder_report_flags_nonadjacent_gps_seam(self) -> None:
        media_set = MODELS.MediaSet(
            source="M3M",
            mode="folder-set",
            set_path=Path("/__unsorted__/M3M/DJI_202603130000_001"),
            media_files=[
                Path("/__unsorted__/M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG"),
                Path("/__unsorted__/M3M/DJI_202603130000_001/DJI_20260313000000_0002_D.JPG"),
                Path("/__unsorted__/M3M/DJI_202603130000_001/DJI_20260313000000_0003_D.JPG"),
                Path("/__unsorted__/M3M/DJI_202603130000_001/DJI_20260313000000_0004_D.JPG"),
            ],
        )
        assignments = [
            MODELS.FileAssignment(
                file_name="DJI_20260313000000_0001_D.JPG",
                dominant_block="N",
                point_count=1,
                block_counts=Counter({"N": 1}),
                point_blocks=["N"],
            ),
            MODELS.FileAssignment(
                file_name="DJI_20260313000000_0002_D.JPG",
                dominant_block="N",
                point_count=1,
                block_counts=Counter({"N": 1}),
                point_blocks=["N"],
            ),
            MODELS.FileAssignment(
                file_name="DJI_20260313000000_0003_D.JPG",
                dominant_block="P",
                point_count=1,
                block_counts=Counter({"P": 1}),
                point_blocks=["P"],
            ),
            MODELS.FileAssignment(
                file_name="DJI_20260313000000_0004_D.JPG",
                dominant_block="P",
                point_count=1,
                block_counts=Counter({"P": 1}),
                point_blocks=["P"],
            ),
        ]
        set_date_info = SET_DATES.SetDateInfo(
            created_date="2026-03-13",
            resolved_via="filename",
            metadata_date="2026-03-13",
            metadata_source="GPSLatitude",
            metadata_file="DJI_20260313000000_0002_D.JPG",
            filename_date="2026-03-13",
            filename_source="filename",
            filename_file="DJI_20260313000000_0001_D.JPG",
            last_modified_date=None,
            last_modified_source=None,
            last_modified_file=None,
            discrepancy_note=None,
        )

        record = SET_REPORTS.build_set_report_record(
            Path("/__unsorted__"),
            media_set,
            assignments,
            set_date_info,
            block_order={"M": 0, "N": 1, "O": 2, "P": 3},
        )

        self.assertIsInstance(record["gps_seam"], dict)
        self.assertEqual(record["primary_block"], "UNKNOWN")
        self.assertEqual(record["routing_note"], "Tied top block counts: N, P")
        self.assertEqual(record["assigned_blocks"], "N (2/4, 50%), P (2/4, 50%)")
        seam = record["gps_seam"]
        assert isinstance(seam, dict)
        self.assertTrue(seam["detected"])
        self.assertEqual(seam["seam_transition"]["before_block"], "N")
        self.assertEqual(seam["seam_transition"]["after_block"], "P")
        self.assertEqual(
            [chunk["block"] for chunk in seam["split_ranges"]],
            ["N", "P"],
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "SORTED_2026-03-13.txt"
            REPORTING.write_report_header(report_path, Path("/__unsorted__"), 1)
            REPORTING.append_report_set(report_path, record)
            text = report_path.read_text(encoding="utf-8")

        self.assertIn("GPS seam detected: N -> P", text)
        self.assertIn("Routing note: Tied top block counts: N, P", text)
        self.assertIn("Assignment evidence: 4 direct, 0 inferred, 0 unknown", text)
        self.assertIn("DJI_20260313000000_0002_D.JPG", text)
        self.assertIn("DJI_20260313000000_0003_D.JPG", text)

    def test_build_set_report_lines_keeps_created_hints_and_chunk_sections(self) -> None:
        set_record = {
            "set": "M3M/DJI_202603130000_001",
            "set_date": "2026-03-13",
            "set_created": {
                "resolved_via": "filename",
                "metadata_date": "2026-03-16",
                "metadata_source": "DateTimeOriginal",
                "metadata_file": "DJI_20260313000000_0002_D.JPG",
                "filename_date": "2026-03-13",
                "filename_file": "DJI_20260313000000_0001_D.JPG",
                "last_modified_date": "2026-03-18",
                "last_modified_source": "S3 LastModified",
                "last_modified_file": "DJI_20260313000000_0001_D.JPG",
                "discrepancy_note": "filename and metadata differ",
            },
            "assigned_blocks": "N (2/4, 50%), P (2/4, 50%)",
            "primary_block": "UNKNOWN",
            "files_analyzed": 4,
            "routing_note": "Tied top block counts: N, P",
            "assignment_stats": {
                "direct_assignments": 4,
                "inferred_assignments": 0,
                "unknown_assignments": 0,
            },
            "destination": "IHV_BLOCKS/UNKNOWN/2026-03-13/M3M/DJI_202603130000_001",
            "filename_chunks": [
                {
                    "start": "DJI_20260313000000_0001_D.JPG",
                    "end": "DJI_20260313000000_0002_D.JPG",
                    "block": "N",
                    "count": 2,
                    "destination": "IHV_BLOCKS/N/2026-03-13/M3M/DJI_202603130000_001",
                }
            ],
            "gps_seam": {
                "detected": True,
                "seam_transition": {
                    "before_block": "N",
                    "after_block": "P",
                    "before_end": "DJI_20260313000000_0002_D.JPG",
                    "after_start": "DJI_20260313000000_0003_D.JPG",
                },
            },
            "video_point_chunks": [
                {
                    "start": 1,
                    "end": 3,
                    "block": "N",
                    "count": 3,
                }
            ],
        }

        lines = REPORTING.build_set_report_lines(set_record)

        self.assertIn("Set created: 2026-03-13 | via filename", lines)
        self.assertIn(
            (
                "Set created metadata: 2026-03-16 | "
                "from DJI_20260313000000_0002_D.JPG | via DateTimeOriginal"
            ),
            lines,
        )
        self.assertIn(
            (
                "Set created last-modified hint: 2026-03-18 | "
                "from DJI_20260313000000_0001_D.JPG | via S3 LastModified"
            ),
            lines,
        )
        self.assertIn("Routing note: Tied top block counts: N, P", lines)
        self.assertIn("Assignment evidence: 4 direct, 0 inferred, 0 unknown", lines)
        self.assertIn("Filename chunks:", lines)
        self.assertIn(
            (
                "  - DJI_20260313000000_0001_D.JPG .. "
                "DJI_20260313000000_0002_D.JPG -> N (2 files) | "
                "IHV_BLOCKS/N/2026-03-13/M3M/DJI_202603130000_001"
            ),
            lines,
        )
        self.assertIn(
            (
                "GPS seam detected: N -> P between "
                "DJI_20260313000000_0002_D.JPG and DJI_20260313000000_0003_D.JPG"
            ),
            lines,
        )
        self.assertIn("Video point chunks:", lines)
        self.assertIn("  - samples 1..3 -> N (3 samples)", lines)

    def test_collect_discrepancy_notes_filters_empty_entries(self) -> None:
        notes = REPORTING.collect_discrepancy_notes(
            [
                {"set_created": {"discrepancy_note": "filename differs"}},
                {"set_created": {"discrepancy_note": ""}},
                {"set_created": None},
                {},
                {"set_created": {"discrepancy_note": "metadata differs"}},
            ]
        )

        self.assertEqual(notes, ["filename differs", "metadata differs"])

    def test_build_json_report_payload_keeps_s3_source_and_media_metadata(self) -> None:
        s3ctx = MODELS.S3Context(
            bucket="ihv-cenic",
            prefix="IHV_UPLOAD/_unsorted",
            endpoint_url="https://s3-west.example.test",
            virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
            temp_root=Path("/__tmp__"),
            keys=["IHV_UPLOAD/_unsorted/I360/clip.mp4"],
            key_set={"IHV_UPLOAD/_unsorted/I360/clip.mp4"},
            object_map={},
        )
        inventory = {
            "I360/clip.mp4": SCAN_INVENTORY.normalize_inventory_entry(
                {
                    "path": "I360/clip.mp4",
                    "type": "file",
                    "size": 1024,
                    "modified": "2026-03-14T12:34:56+00:00",
                    "etag": "etag-clip",
                }
            )
        }

        payload = REPORTING.build_json_report_payload(
            s3ctx.virtual_root,
            run_date="2026-03-13",
            report_text_path=Path("/tmp/SORTED_2026-03-13.txt"),
            inventory_summary=SCAN_INVENTORY.inventory_counts(inventory),
            inventory=inventory,
            tree={"I360": {"clip.mp4": {"type": "file"}}},
            changes={"added": [], "changed": [], "deleted": []},
            set_reports=[
                {
                    "set": "I360/clip.mp4",
                    "set_created": {"discrepancy_note": "late metadata"},
                }
            ],
            processed_sets=1,
            source=RUNTIME.build_source_payload(s3ctx.virtual_root, s3ctx),
            media_metadata={"IHV_UPLOAD/_unsorted/I360/clip.mp4#etag-clip": {"a": "b"}},
        )

        self.assertEqual(payload["schema_version"], 3)
        self.assertEqual(payload["processed_sets"], 1)
        self.assertEqual(payload["run_date"], "2026-03-13")
        self.assertEqual(
            payload["source"],
            {
                "mode": "s3",
                "bucket": "ihv-cenic",
                "prefix": "IHV_UPLOAD/_unsorted",
                "endpoint_url": "https://s3-west.example.test",
            },
        )
        self.assertEqual(payload["inventory_summary"]["files"], 1)
        self.assertEqual(
            payload["media_metadata"],
            {"IHV_UPLOAD/_unsorted/I360/clip.mp4#etag-clip": {"a": "b"}},
        )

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

            with patch.object(GPS_LOCALIZATION.subprocess, "run", side_effect=fake_run):
                with patch.object(GPS_LOCALIZATION.time, "sleep") as sleep_mock:
                    result = GPS_LOCALIZATION.s3_download_rel(s3ctx, "I360/clip.mp4")

            self.assertEqual(result, local_path)
            self.assertEqual(local_path.read_text(encoding="utf-8"), "complete")
            sleep_mock.assert_called_once_with(
                GPS_LOCALIZATION.S3_DOWNLOAD_RETRY_DELAYS_SECONDS[0]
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

            with patch.object(GPS_LOCALIZATION.subprocess, "run", side_effect=fake_run):
                with patch.object(GPS_LOCALIZATION.time, "sleep") as sleep_mock:
                    expected_message = (
                        "Failed to download "
                        "s3://ihv-cenic/IHV_UPLOAD/_unsorted/I360/clip.mp4 after 3 attempts"
                    )
                    with self.assertRaisesRegex(
                        RuntimeError,
                        expected_message,
                    ):
                        GPS_LOCALIZATION.s3_download_rel(s3ctx, "I360/clip.mp4")

            self.assertFalse(local_path.exists())
            self.assertFalse(local_path.parent.exists())
            self.assertEqual(sleep_mock.call_count, 2)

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
