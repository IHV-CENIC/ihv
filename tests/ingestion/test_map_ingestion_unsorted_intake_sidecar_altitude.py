"""Tests for unsorted-intake sidecar altitude parsers."""

from __future__ import annotations

from ingestion.intake import unsorted_intake_sidecar_gps
from ingestion.media.altitude_samples import AltitudeSample
from ingestion.intake.unsorted_intake_sidecar_gps import (
    _parse_sidecar_altitude_samples_text as parse_sidecar_altitude_samples_text,
)


def test_parse_sidecar_altitude_samples_prefers_relative_height() -> None:
    """Sidecar parsing retains source/reference evidence for DJI altitude samples."""

    assert parse_sidecar_altitude_samples_text(
        (
            "[latitude: 38.5001] [longitude: -122.4001] "
            "[rel_alt: 32.4 abs_alt: 91.2]\n"
            "[latitude: 38.5002] [longitude: -122.4002] [abs_alt: 92.2]\n"
        ),
        ".srt",
    ) == [
        AltitudeSample(32.4, tag="rel_alt", reference="relative"),
        AltitudeSample(92.2, tag="abs_alt", reference="absolute"),
    ]
    assert parse_sidecar_altitude_samples_text(
        "time,latitude,longitude,relative_altitude\n0,38.5,-122.4,31.5\n",
        ".csv",
    ) == [AltitudeSample(31.5, tag="relative_altitude", reference="relative")]
    assert parse_sidecar_altitude_samples_text(
        '<gpx><trkpt lat="38.51" lon="-122.41"><ele>45.6</ele></trkpt></gpx>',
        ".gpx",
    ) == [AltitudeSample(45.6, tag="ele", reference="elevation")]
    assert parse_sidecar_altitude_samples_text(
        (
            "1\t601829.982736\t[2401]\t-45,N\t-27,E\t81,V\t"
            "38.45976033,Lat\t-122.89327743,Lon\t60.683,Ellh\t"
            "59.125,HMSL\t50,Q\n"
        ),
        ".mrk",
    ) == [AltitudeSample(59.125, tag="HMSL", reference="msl")]


def test_labeled_sidecar_parsing_keeps_per_format_label_and_value_order() -> None:
    """The shared line parser reads each format's own label and value positions."""

    assert parse_sidecar_altitude_samples_text(
        "1\t601829.9\t[2401]\t60.683,Ellh\t50,Q\n2\t601830.9\t[2402]\t61.5,Alt\t50,Q\n",
        ".mrk",
    ) == [
        AltitudeSample(60.683, tag="Ellh", reference="ellipsoid"),
        AltitudeSample(61.5, tag="Alt", reference="unspecified"),
    ]
    assert parse_sidecar_altitude_samples_text(
        "[abs_alt: 91.2 rel_alt: 32.4]\n[gps_alt: 88.1]\n",
        ".srt",
    ) == [
        AltitudeSample(32.4, tag="rel_alt", reference="relative"),
        AltitudeSample(88.1, tag="gps_alt", reference="gps"),
    ]


def test_sidecar_altitude_parser_does_not_restore_raw_value_wrapper() -> None:
    """Altitude parsing stays private to the shared sidecar report owner."""

    assert not hasattr(unsorted_intake_sidecar_gps, "parse_sidecar_altitudes_text")
