"""Tests for embedded GPS ExifTool parser helpers."""

from __future__ import annotations

from map.ingestion.embedded_gps_exiftool import (
    parse_exiftool_gps_metadata_csv,
    parse_exiftool_gps_output,
    parse_insta360_embedded_gps_text,
)


def test_parse_exiftool_gps_output_skips_invalid_and_samples_points() -> None:
    """Parse ExifTool latitude/longitude lines into bounded GPS points."""

    points = parse_exiftool_gps_output(
        "\n".join(
            [
                "not-a-point",
                "0,0",
                "38.5001,-122.4001",
                "38.5002,-122.4002",
                "95,-122.4",
                "38.5003,-122.4003",
            ]
        ),
        sample_every=1,
        max_points=2,
    )

    assert points == [(-122.4001, 38.5001), (-122.4002, 38.5002)]


def test_parse_insta360_embedded_gps_text_samples_and_limits_points() -> None:
    """Expanded GPS text parsing should support sampling and decimal hemisphere values."""

    points = parse_insta360_embedded_gps_text(
        "\n".join(
            [
                "GPS Latitude: 38.5001 N",
                "GPS Longitude: 122.4001 W",
                "GPS Latitude: 38.5002 N",
                "GPS Longitude: 122.4002 W",
                "GPS Latitude: 38.5003 N",
                "GPS Longitude: 122.4003 W",
            ]
        ),
        sample_every=2,
        max_points=1,
    )

    assert points == [(-122.4001, 38.5001)]


def test_parse_exiftool_gps_metadata_csv_prefers_relative_altitude() -> None:
    """Raw ExifTool CSV parsing should choose relative altitude when present."""

    metadata = parse_exiftool_gps_metadata_csv(
        (
            "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude,AbsoluteAltitude,"
            "RelativeAltitude\n"
            "image.jpg,38.5001,-122.4001,91.2,101.2,31.2\n"
            "image.jpg,38.5002,-122.4002,92.2,102.2,\n"
        ),
        sample_every=1,
        max_points=1,
    )

    assert metadata["image.jpg"] == {
        "altitudes": [31.2, 92.2],
        "points": [(-122.4001, 38.5001)],
    }
