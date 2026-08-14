"""Direct compact and expanded ExifTool GPS text-parser regressions."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.ihv_sorter import gps_exiftool_parsing
from scripts.ihv_sorter.gps_exiftool_parsing import (
    parse_exiftool_latlon_lines,
    parse_insta360_embedded_gps_text,
)
from scripts.ihv_sorter.gps_coordinates import is_zero_gps_point


def test_parse_insta360_embedded_gps_text_reads_expanded_blocks() -> None:
    """Parse repeated Insta360 GPS telemetry blocks from expanded ExifTool output."""

    points = parse_insta360_embedded_gps_text(
        "\n".join(
            [
                "GPS Date/Time                   : 2026:01:07 21:01:01.4Z",
                "GPS Latitude                    : 38 deg 27' 21.23\" N",
                "GPS Longitude                   : 122 deg 53' 47.77\" W",
                "GPS Speed                       : 3.9775",
                "GPS Date/Time                   : 2026:01:07 21:01:01.5Z",
                "GPS Latitude                    : 38 deg 27' 21.25\" N",
                "GPS Longitude                   : 122 deg 53' 47.75\" W",
                "GPS Speed                       : 3.996",
            ]
        ),
        sample_every=1,
        max_points=0,
    )

    assert len(points) == 2
    assert points[0] == pytest.approx((-122.89660277777778, 38.45589722222222))
    assert points[1] == pytest.approx((-122.89659722222222, 38.45590277777778))


def test_compact_and_expanded_parsers_share_zero_coordinate_sentinel() -> None:
    """Reject ExifTool's missing ``0,0`` pair through the coordinate owner."""

    compact_points = parse_exiftool_latlon_lines(
        "0,0\n38.5001,-122.4001\n",
        sample_every=1,
        max_points=0,
    )
    expanded_points = parse_insta360_embedded_gps_text(
        "\n".join(
            [
                "GPS Latitude: 0 N",
                "GPS Longitude: 0 E",
                "GPS Latitude: 38.5001 N",
                "GPS Longitude: 122.4001 W",
            ]
        ),
        sample_every=1,
        max_points=0,
    )
    parser_source = Path(gps_exiftool_parsing.__file__).read_text(encoding="utf-8")

    assert is_zero_gps_point((0.0, 0.0))
    assert not is_zero_gps_point((-122.4001, 38.5001))
    assert compact_points == [(-122.4001, 38.5001)]
    assert expanded_points == [(-122.4001, 38.5001)]
    assert (
        "from .gps_coordinates import coerce_nonzero_gps_point, is_zero_gps_point"
        in parser_source
    )
    assert "def _is_zero_zero_point(" not in parser_source


def test_parse_exiftool_latlon_lines_downsamples_full_stream() -> None:
    """Skip invalid compact rows and preserve the first and last valid GPS point."""

    points = parse_exiftool_latlon_lines(
        "\n".join(
            [
                "not-a-point",
                "38.5001,-122.4001",
                "38.5002,-122.4002",
                "95,-122.4",
                "38.5003,-122.4003",
                "38.5004,-122.4004",
            ]
        ),
        sample_every=1,
        max_points=2,
    )

    assert points == [(-122.4001, 38.5001), (-122.4004, 38.5004)]


def test_parse_insta360_embedded_gps_text_downsamples_full_stream() -> None:
    """Preserve the first and last GPS point in bounded expanded output."""

    points = parse_insta360_embedded_gps_text(
        "\n".join(
            [
                "GPS Latitude: 38.5001 N",
                "GPS Longitude: 122.4001 W",
                "GPS Latitude: 38.5002 N",
                "GPS Longitude: 122.4002 W",
                "GPS Latitude: 38.5003 N",
                "GPS Longitude: 122.4003 W",
                "GPS Latitude: 38.5004 N",
                "GPS Longitude: 122.4004 W",
            ]
        ),
        sample_every=1,
        max_points=2,
    )

    assert points == [(-122.4001, 38.5001), (-122.4004, 38.5004)]
