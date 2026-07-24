"""Regression tests for the field-capture planning helper."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from GIS.field_capture.drone_schedule_inputs_sources import (
    classify_style,
    parse_style_color,
)
from GIS.field_capture import i360_calibration
from GIS.field_capture.i360_calibration_sources import (
    parse_i360_duration_dumps,
    parse_i360_report_candidates,
)


def test_parse_style_color_resolves_style_map_normal_pair() -> None:
    """Resolve block style colors through the shared KML style-selector path."""
    document = ET.fromstring(
        """<Document xmlns="http://www.opengis.net/kml/2.2">
          <Style id="normal-style">
            <LineStyle><color>ff06ff21</color></LineStyle>
            <PolyStyle><color>8006ff21</color><fill>1</fill></PolyStyle>
          </Style>
          <StyleMap id="block-style">
            <Pair><key>highlight</key><styleUrl>#ignored-style</styleUrl></Pair>
            <Pair><key>normal</key><styleUrl>#normal-style</styleUrl></Pair>
          </StyleMap>
        </Document>"""
    )

    style = parse_style_color(document, "#block-style")

    assert style == {
        "line_color": "ff06ff21",
        "poly_color": "8006ff21",
        "fill": "1",
    }
    assert classify_style(style) == "green-shaded"


def test_parse_i360_duration_dumps_uses_filename_only(tmp_path: Path) -> None:
    """Load clip durations by basename even when the dump uses repo-relative paths."""

    dump_dir = tmp_path / "metadata_dumps"
    dump_dir.mkdir()
    (dump_dir / "sample.ffprobe.json").write_text(
        json.dumps(
            {
                "format": {
                    "filename": (
                        "splat/s3-mount/ihv-cenic/IHV_UPLOAD/_unsorted/"
                        "I360/DCIM/Camera01/VID_20260107_120100_00_022.insv"
                    ),
                    "duration": "1060.25",
                }
            }
        ),
        encoding="utf-8",
    )

    assert parse_i360_duration_dumps(dump_dir) == {"VID_20260107_120100_00_022.insv": 1060.25}


def test_parse_i360_report_candidates_keeps_video_point_chunks(tmp_path: Path) -> None:
    """Keep the report parser's block and point-range contract independent of calibration."""

    report_path = tmp_path / "i360-report.txt"
    report_path.write_text(
        "Set: /capture/VID_20260107_120100_00_022.insv\n"
        "Assigned blocks: H4\n"
        "Video point chunks:\n"
        "  - samples 10..12 -> H4 (3 samples)\n"
        "Filename chunks:\n",
        encoding="utf-8",
    )

    records = parse_i360_report_candidates((report_path,))

    assert records == {
        "VID_20260107_120100_00_022.insv": {
            "set": "/capture/VID_20260107_120100_00_022.insv",
            "file_name": "VID_20260107_120100_00_022.insv",
            "assigned_blocks": "H4",
            "video_point_chunks": [
                {"start": 10, "end": 12, "block": "H4", "count": 3},
            ],
            "report_path": "i360-report.txt",
        }
    }


def test_calibration_builder_uses_direct_file_source_owner() -> None:
    """Prevent the planner-facing calibration module from retaining source-file parsing."""

    calibration_source = Path(i360_calibration.__file__).read_text(encoding="utf-8")
    source_owner = Path(i360_calibration.__file__).with_name("i360_calibration_sources.py")

    assert "from GIS.field_capture.i360_calibration_sources import (" in calibration_source
    assert "def parse_i360_duration_dumps" not in calibration_source
    assert "def parse_i360_report_candidates" not in calibration_source
    assert "def parse_i360_duration_dumps" in source_owner.read_text(encoding="utf-8")
    assert "def parse_i360_report_candidates" in source_owner.read_text(encoding="utf-8")
