"""Tests for embedded GPS ExifTool parser helpers."""

from __future__ import annotations

from map.ingestion.altitude_metadata import AltitudeSample
from map.ingestion.embedded_gps_exiftool import (
    parse_exiftool_gps_metadata_csv,
    parse_exiftool_gps_output,
    parse_insta360_embedded_gps_text,
)
from scripts.ihv_sorter.gps_exiftool_parsing import (
    parse_exiftool_latlon_lines as shared_parse_exiftool_latlon_lines,
)


def test_parse_exiftool_gps_output_skips_invalid_and_samples_evenly() -> None:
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

    assert points == [(-122.4001, 38.5001), (-122.4003, 38.5003)]


def test_parse_exiftool_gps_output_uses_shared_latlon_sampling() -> None:
    """Map parser facade should match the shared sorter ExifTool parser owner."""

    output = "\n".join(
        [
            "38.5001,-122.4001",
            "38.5002,-122.4002",
            "38.5003,-122.4003",
            "38.5004,-122.4004",
        ]
    )

    assert parse_exiftool_gps_output(
        output,
        sample_every=1,
        max_points=2,
    ) == shared_parse_exiftool_latlon_lines(
        output,
        sample_every=1,
        max_points=2,
    )


def test_parse_insta360_embedded_gps_text_samples_full_stream_evenly() -> None:
    """Expanded GPS text parsing should keep full-stream endpoints when bounded."""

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
        "altitude_samples": [
            AltitudeSample(31.2, tag="RelativeAltitude", reference="relative"),
            AltitudeSample(92.2, tag="GPSAltitude", reference="gps"),
        ],
        "altitudes": [31.2, 92.2],
        "points": [(-122.4001, 38.5001)],
    }


def test_parse_exiftool_gps_metadata_csv_downsamples_points_evenly() -> None:
    """CSV metadata parsing should downsample after reading all telemetry rows."""

    metadata = parse_exiftool_gps_metadata_csv(
        (
            "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude\n"
            "video.mp4,38.5001,-122.4001,91.2\n"
            "video.mp4,38.5002,-122.4002,92.2\n"
            "video.mp4,38.5003,-122.4003,93.2\n"
            "video.mp4,38.5004,-122.4004,94.2\n"
        ),
        sample_every=1,
        max_points=2,
    )

    assert metadata["video.mp4"] == {
        "altitude_samples": [
            AltitudeSample(91.2, tag="GPSAltitude", reference="gps"),
            AltitudeSample(92.2, tag="GPSAltitude", reference="gps"),
            AltitudeSample(93.2, tag="GPSAltitude", reference="gps"),
            AltitudeSample(94.2, tag="GPSAltitude", reference="gps"),
        ],
        "altitudes": [91.2, 92.2, 93.2, 94.2],
        "points": [(-122.4001, 38.5001), (-122.4004, 38.5004)],
    }


def test_parse_exiftool_gps_metadata_csv_skips_invalid_coordinates() -> None:
    """CSV metadata parsing should share ExifTool coordinate validity rules."""

    metadata = parse_exiftool_gps_metadata_csv(
        (
            "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude\n"
            "video.mp4,0,0,91.2\n"
            "video.mp4,95,-122.4002,92.2\n"
            "video.mp4,38.5003,-122.4003,93.2\n"
        ),
        sample_every=1,
        max_points=0,
    )

    assert metadata["video.mp4"] == {
        "altitude_samples": [
            AltitudeSample(91.2, tag="GPSAltitude", reference="gps"),
            AltitudeSample(92.2, tag="GPSAltitude", reference="gps"),
            AltitudeSample(93.2, tag="GPSAltitude", reference="gps"),
        ],
        "altitudes": [91.2, 92.2, 93.2],
        "points": [(-122.4003, 38.5003)],
    }
