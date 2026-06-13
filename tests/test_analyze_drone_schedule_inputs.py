"""Regression tests for the field-capture planning helper."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from GIS.field_capture.analyze_drone_schedule_inputs import (
    classify_style,
    parse_style_color,
)
import GIS.field_capture.i360_calibration as i360_calibration

parse_i360_duration_dumps = i360_calibration.parse_i360_duration_dumps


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

    i360_calibration.I360_METADATA_DUMPS = dump_dir

    assert parse_i360_duration_dumps() == {"VID_20260107_120100_00_022.insv": 1060.25}
