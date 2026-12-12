"""Tests for local embedded GPS CSV normalization."""

from __future__ import annotations

from ingestion.media.gps_evidence import embedded_local as embedded_gps_local
from ingestion.gps.altitude_samples import AltitudeSample
from ingestion.media.gps_evidence.embedded_local import _update_exiftool_gps_metadata_results


def test_local_embedded_gps_exposes_only_extraction_operations() -> None:
    """The local extractor keeps shared altitude and sampling helpers private."""

    assert "AltitudeSample" not in embedded_gps_local.__dict__
    assert "altitude_sample" not in embedded_gps_local.__dict__
    assert "_row_altitude" not in embedded_gps_local.__dict__
    assert "coerce_nonzero_gps_point" not in embedded_gps_local.__dict__
    assert "sample_gps_points" not in embedded_gps_local.__dict__
    assert embedded_gps_local.__all__ == [
        "extract_local_embedded_gps_metadata",
        "extract_local_embedded_gps_metadata_batch",
    ]


def test_local_csv_accumulation_prefers_relative_altitude() -> None:
    """Raw ExifTool CSV parsing should choose relative altitude when present."""

    metadata = {}
    _update_exiftool_gps_metadata_results(
        (
            "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude,AbsoluteAltitude,"
            "RelativeAltitude\n"
            "image.jpg,38.5001,-122.4001,91.2,101.2,31.2\n"
            "image.jpg,38.5002,-122.4002,92.2,102.2,\n"
        ),
        metadata,
        sample_every=1,
        max_points=1,
    )

    assert metadata["image.jpg"] == {
        "altitude_samples": [
            AltitudeSample(31.2, tag="RelativeAltitude", reference="relative"),
            AltitudeSample(92.2, tag="GPSAltitude", reference="gps"),
        ],
        "points": [(-122.4001, 38.5001)],
    }


def test_local_csv_accumulation_downsamples_points_evenly() -> None:
    """CSV metadata parsing should downsample after reading all telemetry rows."""

    metadata = {}
    _update_exiftool_gps_metadata_results(
        (
            "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude\n"
            "video.mp4,38.5001,-122.4001,91.2\n"
            "video.mp4,38.5002,-122.4002,92.2\n"
            "video.mp4,38.5003,-122.4003,93.2\n"
            "video.mp4,38.5004,-122.4004,94.2\n"
        ),
        metadata,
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
        "points": [(-122.4001, 38.5001), (-122.4004, 38.5004)],
    }


def test_local_csv_accumulation_skips_invalid_coordinates() -> None:
    """CSV metadata parsing should share ExifTool coordinate validity rules."""

    metadata = {}
    _update_exiftool_gps_metadata_results(
        (
            "SourceFile,GPSLatitude,GPSLongitude,GPSAltitude\n"
            "video.mp4,0,0,91.2\n"
            "video.mp4,95,-122.4002,92.2\n"
            "video.mp4,38.5003,-122.4003,93.2\n"
        ),
        metadata,
        sample_every=1,
        max_points=0,
    )

    assert metadata["video.mp4"] == {
        "altitude_samples": [
            AltitudeSample(91.2, tag="GPSAltitude", reference="gps"),
            AltitudeSample(92.2, tag="GPSAltitude", reference="gps"),
            AltitudeSample(93.2, tag="GPSAltitude", reference="gps"),
        ],
        "points": [(-122.4003, 38.5003)],
    }
