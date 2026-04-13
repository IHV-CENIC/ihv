"""Coverage-focused tests for metadata and K8s helper scripts."""

from __future__ import annotations

import csv
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests.test_helper_scripts_test_support import (
    BUILD_I360_TABLE_PATH,
    CHECK_RATIO,
)
from tests.test_ihv_module_loaders import load_module_from_path


class HelperScriptMetadataCoverageTests(unittest.TestCase):
    """Cover the metadata and K8s helper script documentation slices."""

    def test_build_i360_embedded_table_generates_expected_rows(self) -> None:
        class NonClosingStringIO(io.StringIO):
            def close(self) -> None:
                self.seek(0)

        input_payloads = {
            "VID_20260107_120100_00_023.exiftool.embedded.txt": (
                "---- File ----\n"
                "File Name : demo.mp4\n"
                "Create Date : 2026:01:07 12:01:00+00:00\n"
                "---- Insta360 ----\n"
                "GPS Latitude : 35 deg 00' 00.00\" N\n"
                "Accelerometer : 0.1 0.2 0.3\n"
                "Unknown 02 : Binary data 12 bytes\n"
            ),
            "VID_20260107_120100_00_022.exiftool.embedded.txt": (
                "---- Track 1 ----\n"
                "Video Frame Rate : 29.97\n"
                "Track Layer : 1\n"
                "Compressor Name : H.264\n"
            ),
        }
        output_buffer = NonClosingStringIO()

        def fake_open(
            path_obj: Path,
            mode: str = "r",
            buffering: int = -1,
            encoding: str | None = None,
            errors: str | None = None,
            newline: str | None = None,
        ):
            del buffering, encoding, errors, newline
            path_name = Path(path_obj).name
            if "r" in mode and path_name in input_payloads:
                return io.StringIO(input_payloads[path_name])
            if "w" in mode and path_name == "I360_EMBEDDED.csv":
                output_buffer.seek(0)
                output_buffer.truncate(0)
                return output_buffer
            raise FileNotFoundError(path_obj)

        stdout = io.StringIO()
        with patch("pathlib.Path.open", new=fake_open), redirect_stdout(stdout):
            module = load_module_from_path("test_build_i360_module", BUILD_I360_TABLE_PATH)

        rows = list(csv.DictReader(io.StringIO(output_buffer.getvalue()), delimiter="|"))
        rows_by_name = {row["field_name"]: row for row in rows}

        self.assertIn("embedded-metadata field table", module.__doc__ or "")
        self.assertIn("header-level or per-frame", module.infer_scope.__doc__ or "")
        self.assertIn("dominant ExifTool group", module.infer_category.__doc__ or "")
        self.assertIn("representation format", module.infer_format.__doc__ or "")
        self.assertIn("short description", module.infer_description.__doc__ or "")
        self.assertIn("GPS Latitude", rows_by_name)
        self.assertEqual(rows_by_name["GPS Latitude"]["category"], "GPS telemetry")
        self.assertEqual(rows_by_name["Accelerometer"]["scope"], "per-frame")
        self.assertEqual(
            rows_by_name["Unknown 02"]["generic_format"],
            "Binary blob descriptor string",
        )
        self.assertEqual(
            module.infer_description("Track Layer"),
            "QuickTime track-level header field.",
        )
        self.assertEqual(module.infer_scope("Custom", 150), "per-frame")
        self.assertEqual(module.infer_category("Model", "System"), "File system")
        self.assertIn("WROTE", stdout.getvalue())

    def test_build_i360_embedded_table_helper_branches_cover_remaining_formats(self) -> None:
        module = load_module_from_path(
            "test_build_i360_branches_module",
            BUILD_I360_TABLE_PATH,
        )

        self.assertEqual(module.infer_scope("Other", 2), "header")
        self.assertEqual(module.infer_category("Field", "QuickTime"), "Container header")
        self.assertEqual(module.infer_category("Field", "UserData"), "Container header")
        self.assertEqual(module.infer_category("Field", "ExifTool"), "Extraction metadata")
        self.assertEqual(module.infer_category("Field", "Elsewhere"), "Other")
        self.assertEqual(
            module.infer_format("GPS Date/Time", "2026:01:07 12:01:00.0Z"),
            "UTC datetime with fractional seconds (YYYY:MM:DD HH:MM:SS.sZ)",
        )
        self.assertEqual(
            module.infer_format("Clip Duration", "00:00:02"),
            "Duration (H:MM:SS or seconds with unit)",
        )
        self.assertEqual(module.infer_format("Track Layer", "1"), "Integer")
        self.assertEqual(module.infer_format("Exposure Time", "1/60"), "Fraction (1/N)")
        self.assertEqual(
            module.infer_format("Matrix Structure", "1 0 0"),
            "Space-separated numeric vector",
        )
        self.assertEqual(module.infer_format("Battery", "80%"), "Percentage string")
        self.assertEqual(module.infer_format("Numeric", "12.5"), "Numeric (int/float)")
        self.assertEqual(module.infer_format("Comment", "free text"), "Free text")
        self.assertEqual(
            module.infer_description("Unknown 99"),
            "Unidentified metadata atom/tag reported by ExifTool.",
        )
        self.assertEqual(
            module.infer_description("Media Duration"),
            "QuickTime media-level header field.",
        )
        self.assertEqual(
            module.infer_description("Audio Channels"),
            "Audio stream descriptor field.",
        )
        self.assertEqual(
            module.infer_description("Image Width"),
            "Video frame dimension descriptor.",
        )
        self.assertEqual(
            module.infer_description("Major Brand"),
            "Container compatibility branding field.",
        )
        self.assertEqual(
            module.infer_description("Create Date"),
            "Container-level creation/modification timestamp.",
        )
        self.assertEqual(
            module.infer_description("Compressor ID"),
            "Codec/compressor identifier field.",
        )
        self.assertEqual(
            module.infer_description("Something Else"),
            "Metadata field extracted from container or embedded telemetry.",
        )

    def test_check_k8s_resource_ratio_helpers_and_main(self) -> None:
        self.assertIn("request-to-limit ratios", CHECK_RATIO.__doc__ or "")
        self.assertIn(
            "CPU quantity into millicores",
            CHECK_RATIO.parse_cpu_to_millicores.__doc__ or "",
        )
        self.assertIn(
            "memory quantity into mebibytes",
            CHECK_RATIO.parse_mem_to_mib.__doc__ or "",
        )
        self.assertIn(
            "ratio violations from YAML manifests",
            CHECK_RATIO.find_ratio_violations.__doc__ or "",
        )
        self.assertIn("command-line ratio checker", CHECK_RATIO.main.__doc__ or "")
        self.assertEqual(CHECK_RATIO.parse_cpu_to_millicores("500m"), 500.0)
        self.assertEqual(CHECK_RATIO.parse_cpu_to_millicores("2"), 2000.0)
        self.assertEqual(CHECK_RATIO.parse_mem_to_mib("512Mi"), 512.0)
        self.assertEqual(CHECK_RATIO.parse_mem_to_mib("2Gi"), 2048.0)

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest_dir = root / "k8s"
            manifest_dir.mkdir()
            (manifest_dir / "job.yaml").write_text(
                "resources:\n"
                "  requests:\n"
                "    cpu: 100m\n"
                "    memory: 128Mi\n"
                "  limits:\n"
                "    cpu: 500m\n"
                "    memory: 512Mi\n",
                encoding="utf-8",
            )

            resolved_root = root.resolve()
            violations = CHECK_RATIO.find_ratio_violations(resolved_root, 1.2, ["k8s"])

            stdout = io.StringIO()
            with (
                patch.object(
                    sys,
                    "argv",
                    ["check", "--root", str(resolved_root), "--manifest-dir", "k8s"],
                ),
                redirect_stdout(stdout),
            ):
                exit_code = CHECK_RATIO.main()

        self.assertEqual(len(violations), 1)
        self.assertIn("cpu 100m->500m", violations[0])
        self.assertEqual(exit_code, 1)
        self.assertIn("-- total violations: 1", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
