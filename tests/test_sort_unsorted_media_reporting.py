"""Sorter reporting, scan, and main-flow regression tests."""

from __future__ import annotations

import tempfile
import unittest
from collections import Counter
from pathlib import Path

from tests.test_sort_unsorted_media_test_support import (
    MODELS,
    REPORTING,
    SCAN_INVENTORY,
    SET_DATE_RESOLUTION,
    SET_REPORTS,
)


class SortUnsortedMediaReportingTests(unittest.TestCase):
    """Validate reporting, inventory diff, and end-to-end sorter output flows."""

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
        set_date_info = SET_DATE_RESOLUTION.SetDateInfo(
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

    def test_chunk_report_helpers_preserve_singular_and_plural_wording(self) -> None:
        filename_lines = REPORTING.build_filename_chunk_report_lines(
            {
                "filename_chunks": [
                    {
                        "start": "IMG_0001.JPG",
                        "end": "IMG_0001.JPG",
                        "block": "N",
                        "count": 1,
                        "destination": "IHV_BLOCKS/N/2026-03-13/set",
                    },
                    {
                        "start": "IMG_0002.JPG",
                        "end": "IMG_0004.JPG",
                        "block": "P",
                        "count": 3,
                        "destination": "IHV_BLOCKS/P/2026-03-13/set",
                    },
                ]
            }
        )
        video_lines = REPORTING.build_video_point_chunk_report_lines(
            {
                "video_point_chunks": [
                    {"start": 4, "end": 4, "block": "N", "count": 1},
                    {"start": 5, "end": 8, "block": "P", "count": 4},
                ]
            }
        )
        assignment_line = REPORTING.build_assignment_evidence_line(
            {
                "assignment_stats": {
                    "direct_assignments": "2",
                    "inferred_assignments": 1,
                    "unknown_assignments": None,
                }
            }
        )

        self.assertEqual(filename_lines[0], "Filename chunks:")
        self.assertEqual(
            filename_lines[1],
            "  - IMG_0001.JPG -> N (1 file) | IHV_BLOCKS/N/2026-03-13/set",
        )
        self.assertEqual(
            filename_lines[2],
            "  - IMG_0002.JPG .. IMG_0004.JPG -> P (3 files) | IHV_BLOCKS/P/2026-03-13/set",
        )
        self.assertEqual(video_lines[0], "Video point chunks:")
        self.assertEqual(video_lines[1], "  - sample 4 -> N (1 sample)")
        self.assertEqual(video_lines[2], "  - samples 5..8 -> P (4 samples)")
        self.assertEqual(
            assignment_line,
            "Assignment evidence: 2 direct, 1 inferred, 0 unknown",
        )

    def test_chunk_report_helpers_preserve_empty_section_behavior(self) -> None:
        self.assertEqual(
            REPORTING.build_filename_chunk_report_lines({}),
            ["Filename chunks:"],
        )
        self.assertEqual(
            REPORTING.build_video_point_chunk_report_lines({}),
            [],
        )

    def test_range_helpers_preserve_contiguous_grouping(self) -> None:
        assignments = [
            MODELS.FileAssignment(
                file_name="IMG_0001.JPG",
                dominant_block="N",
                point_count=1,
                block_counts=Counter({"N": 1}),
                point_blocks=["N"],
            ),
            MODELS.FileAssignment(
                file_name="IMG_0002.JPG",
                dominant_block="N",
                point_count=1,
                block_counts=Counter({"N": 1}),
                point_blocks=["N"],
            ),
            MODELS.FileAssignment(
                file_name="IMG_0003.JPG",
                dominant_block="P",
                point_count=1,
                block_counts=Counter({"P": 1}),
                point_blocks=["P"],
            ),
            MODELS.FileAssignment(
                file_name="IMG_0004.JPG",
                dominant_block="UNKNOWN",
                point_count=1,
                block_counts=Counter({"UNKNOWN": 1}),
                point_blocks=["UNKNOWN"],
            ),
            MODELS.FileAssignment(
                file_name="IMG_0005.JPG",
                dominant_block="UNKNOWN",
                point_count=1,
                block_counts=Counter({"UNKNOWN": 1}),
                point_blocks=["UNKNOWN"],
            ),
        ]

        self.assertEqual(
            SET_REPORTS.compress_value_ranges(
                assignments,
                get_value=lambda assignment: assignment.dominant_block,
            ),
            [
                (1, 2, "N", 2),
                (3, 3, "P", 1),
                (4, 5, "UNKNOWN", 2),
            ],
        )
        self.assertEqual(
            SET_REPORTS.compress_value_ranges(
                ["N", "N", "P", "UNKNOWN", "UNKNOWN"],
                get_value=lambda label: label,
            ),
            [
                (1, 2, "N", 2),
                (3, 3, "P", 1),
                (4, 5, "UNKNOWN", 2),
            ],
        )

    def test_destination_path_preserves_folder_and_file_leaf_contracts(self) -> None:
        folder_set = MODELS.MediaSet(
            source="M3M",
            mode="folder-set",
            set_path=Path("/__unsorted__/M3M/DJI_202603130000_001"),
            media_files=[Path("/__unsorted__/M3M/DJI_202603130000_001/frame_0001.JPG")],
        )
        video_set = MODELS.MediaSet(
            source="I360",
            mode="i360-video-set",
            set_path=Path("/__unsorted__/I360/clip.mp4"),
            media_files=[Path("/__unsorted__/I360/clip.mp4")],
        )

        self.assertEqual(
            SET_REPORTS.build_destination_path(folder_set, "N", "2026-03-13"),
            "IHV_BLOCKS/N/2026-03-13/M3M/DJI_202603130000_001",
        )
        self.assertEqual(
            SET_REPORTS.build_destination_path(
                folder_set,
                "P",
                "2026-03-13",
                file_name="frame_0001.JPG",
            ),
            "IHV_BLOCKS/P/2026-03-13/M3M/DJI_202603130000_001",
        )
        self.assertEqual(
            SET_REPORTS.build_destination_path(video_set, "", "2026-03-13"),
            "IHV_BLOCKS/UNKNOWN/2026-03-13/I360/clip.mp4",
        )
        self.assertEqual(
            SET_REPORTS.build_destination_path(
                video_set,
                "Q",
                "2026-03-13",
                file_name="frame_001.JPG",
            ),
            "IHV_BLOCKS/Q/2026-03-13/I360/frame_001.JPG",
        )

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
            source=REPORTING.build_source_payload(s3ctx.virtual_root, s3ctx),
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


if __name__ == "__main__":
    unittest.main()
