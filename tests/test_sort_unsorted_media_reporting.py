"""Tests for persistent unsorted-media reporting helpers."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = REPO_ROOT / "scripts" / "sort_unsorted_media_by_block.py"
if not MODULE_PATH.exists():
    MODULE_PATH = REPO_ROOT / "tmp" / "sort_unsorted_media_by_block.py"
KML_DIR = REPO_ROOT / "GIS" / "BLOCKS"
if not KML_DIR.exists():
    KML_DIR = REPO_ROOT / "GIS" / "_archive" / "BLOCKS"
SPEC = importlib.util.spec_from_file_location("sort_unsorted_media_by_block", MODULE_PATH)
assert SPEC is not None
assert SPEC.loader is not None
SORTER = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = SORTER
SPEC.loader.exec_module(SORTER)


class SortUnsortedMediaReportingTests(unittest.TestCase):
    """Validate persistent report helpers without requiring live S3 access."""

    def test_build_set_date_info_prefers_metadata_and_notes_discrepancy(self) -> None:
        media_set = SORTER.MediaSet(
            source="M3M",
            mode="folder-set",
            set_path=Path("/__tmp__/M3M/DJI_202603130000_001"),
            media_files=[
                Path("/__tmp__/M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG")
            ],
        )

        with patch.object(
            SORTER,
            "extract_metadata_capture_date",
            return_value=(dt.date(2026, 3, 16), "DateTimeOriginal"),
        ):
            info = SORTER.build_set_date_info(
                media_set,
                "2026-03-20",
                s3ctx=None,
                use_exiftool=True,
                exiftool_cmd="exiftool",
            )

        self.assertEqual(info.created_date, "2026-03-16")
        self.assertEqual(info.metadata_date, "2026-03-16")
        self.assertEqual(info.filename_date, "2026-03-13")
        self.assertEqual(info.metadata_source, "DateTimeOriginal")
        self.assertIn("differ by 3 days", info.discrepancy_note or "")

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
            "A": SORTER.normalize_inventory_entry(
                {
                    "path": "A",
                    "type": "directory",
                    "size": None,
                    "modified": None,
                    "etag": None,
                }
            ),
            "A/old.txt": SORTER.normalize_inventory_entry(
                {
                    "path": "A/old.txt",
                    "type": "file",
                    "size": 12,
                    "modified": "2026-03-13T00:00:00+00:00",
                    "etag": None,
                }
            ),
            "A/new.txt": SORTER.normalize_inventory_entry(
                {
                    "path": "A/new.txt",
                    "type": "file",
                    "size": 3,
                    "modified": "2026-03-13T00:00:00+00:00",
                    "etag": None,
                }
            ),
        }

        changes = SORTER.diff_inventory(previous_inventory, current_inventory)

        self.assertEqual([item["path"] for item in changes["added"]], ["A/new.txt"])
        self.assertEqual([item["path"] for item in changes["changed"]], ["A/old.txt"])
        self.assertEqual([item["path"] for item in changes["deleted"]], ["deleted.txt"])
        self.assertIn(
            "size: 10 -> 12",
            SORTER.describe_inventory_change(changes["changed"][0]),
        )

    def test_inventory_tree_contains_directory_and_file_nodes(self) -> None:
        inventory = {
            "M3M": SORTER.normalize_inventory_entry(
                {
                    "path": "M3M",
                    "type": "directory",
                    "size": None,
                    "modified": None,
                    "etag": None,
                }
            ),
            "M3M/set1": SORTER.normalize_inventory_entry(
                {
                    "path": "M3M/set1",
                    "type": "directory",
                    "size": None,
                    "modified": None,
                    "etag": None,
                }
            ),
            "M3M/set1/file.jpg": SORTER.normalize_inventory_entry(
                {
                    "path": "M3M/set1/file.jpg",
                    "type": "file",
                    "size": 42,
                    "modified": "2026-03-13T00:00:00+00:00",
                    "etag": None,
                }
            ),
        }

        tree = SORTER.build_inventory_tree(inventory)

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
            SORTER.write_report_header(
                report_path,
                Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
                None,
            )
            SORTER.append_change_summary(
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
        media_set = SORTER.MediaSet(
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
            SORTER.FileAssignment(
                file_name="DJI_20260313000000_0001_D.JPG",
                dominant_block="N",
                point_count=1,
                block_counts=SORTER.Counter({"N": 1}),
                point_blocks=["N"],
            ),
            SORTER.FileAssignment(
                file_name="DJI_20260313000000_0002_D.JPG",
                dominant_block="N",
                point_count=1,
                block_counts=SORTER.Counter({"N": 1}),
                point_blocks=["N"],
            ),
            SORTER.FileAssignment(
                file_name="DJI_20260313000000_0003_D.JPG",
                dominant_block="P",
                point_count=1,
                block_counts=SORTER.Counter({"P": 1}),
                point_blocks=["P"],
            ),
            SORTER.FileAssignment(
                file_name="DJI_20260313000000_0004_D.JPG",
                dominant_block="P",
                point_count=1,
                block_counts=SORTER.Counter({"P": 1}),
                point_blocks=["P"],
            ),
        ]
        set_date_info = SORTER.SetDateInfo(
            created_date="2026-03-13",
            metadata_date="2026-03-13",
            metadata_source="GPSLatitude",
            metadata_file="DJI_20260313000000_0002_D.JPG",
            filename_date="2026-03-13",
            filename_source="filename",
            filename_file="DJI_20260313000000_0001_D.JPG",
            discrepancy_note=None,
        )

        record = SORTER.build_set_report_record(
            Path("/__unsorted__"),
            media_set,
            assignments,
            set_date_info,
            block_order={"M": 0, "N": 1, "O": 2, "P": 3},
        )

        self.assertIsInstance(record["gps_seam"], dict)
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
            SORTER.write_report_header(report_path, Path("/__unsorted__"), 1)
            SORTER.append_report_set(report_path, record)
            text = report_path.read_text(encoding="utf-8")

        self.assertIn("GPS seam detected: N -> P", text)
        self.assertIn("DJI_20260313000000_0002_D.JPG", text)
        self.assertIn("DJI_20260313000000_0003_D.JPG", text)

    def test_s3_media_context_removes_downloaded_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            s3ctx = SORTER.S3Context(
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

            with patch.object(SORTER, "s3_download_rel", side_effect=fake_download):
                with SORTER.ensure_s3_media_local(s3ctx, virtual_media) as local_media:
                    self.assertTrue(local_media.exists())
                    self.assertTrue(sidecar_path.exists())

            self.assertFalse((temp_root / "I360" / "clip.mp4").exists())
            self.assertFalse(sidecar_path.exists())
            self.assertFalse((temp_root / "I360").exists())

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
            first_file.write_bytes(b"")
            (set_dir / "flight_track.csv").write_text(
                "latitude,longitude\n0,0\n0,0\n",
                encoding="utf-8",
            )

            report_path = out_dir / "SORTED_2026-03-13.txt"
            json_path = out_dir / "unsorted_media_report.json"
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
                "--date",
                "2026-03-13",
                "--source",
                "m3m",
                "--no-exiftool",
            ]

            with patch.object(sys, "argv", first_argv):
                exit_code = SORTER.main()
            self.assertEqual(exit_code, 0)
            self.assertTrue(report_path.exists())
            self.assertTrue(json_path.exists())

            first_payload = json.loads(json_path.read_text(encoding="utf-8"))
            first_report = report_path.read_text(encoding="utf-8")

            self.assertEqual(first_payload["processed_sets"], 1)
            self.assertEqual(first_payload["changes"]["deleted"], [])
            self.assertEqual(first_payload["sets"][0]["set_created"]["date"], "2026-03-13")
            self.assertEqual(
                first_payload["sets"][0]["set_created"]["filename_date"],
                "2026-03-13",
            )
            self.assertIsNone(first_payload["sets"][0]["set_created"]["metadata_date"])
            self.assertIn(
                "No previous JSON report found; baseline created from this run.",
                first_report,
            )
            self.assertIn("Set created: 2026-03-13", first_report)
            self.assertIn(
                "Set created filename hint: 2026-03-13 | from DJI_20260313000000_0001_D.JPG",
                first_report,
            )
            self.assertNotIn("Timestamp:", first_report)

            first_file.unlink()
            second_file.write_bytes(b"")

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
                "--date",
                "2026-03-13",
                "--source",
                "m3m",
                "--no-exiftool",
            ]

            with patch.object(sys, "argv", second_argv):
                exit_code = SORTER.main()
            self.assertEqual(exit_code, 0)

            second_payload = json.loads(json_path.read_text(encoding="utf-8"))
            second_report = report_path.read_text(encoding="utf-8")

            self.assertEqual(len(second_payload["changes"]["added"]), 1)
            self.assertEqual(len(second_payload["changes"]["deleted"]), 1)
            self.assertEqual(
                second_payload["changes"]["added"][0]["path"],
                "M3M/DJI_202603130000_001/DJI_20260313000000_0002_D.JPG",
            )
            self.assertEqual(
                second_payload["changes"]["deleted"][0]["path"],
                "M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG",
            )
            self.assertIn("Added entries: 1", second_report)
            self.assertIn("Deleted entries: 1", second_report)
            self.assertNotIn("Added entries detail:", second_report)
            self.assertNotIn("Deleted entries detail:", second_report)


if __name__ == "__main__":
    unittest.main()
