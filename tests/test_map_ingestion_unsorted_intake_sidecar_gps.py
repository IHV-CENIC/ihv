"""Tests for unsorted-intake sidecar GPS parsers."""

from __future__ import annotations

from map.ingestion.unsorted_intake_sidecar_gps import (
    parse_sidecar_altitudes_text,
    parse_sidecar_gps_points_text,
)


def test_parse_sidecar_gps_points_text_supports_srt_csv_and_gpx() -> None:
    """Sidecar parsing extracts GPS points from common field metadata formats."""

    assert parse_sidecar_gps_points_text(
        "[latitude: 38.5001] [longitude: -122.4001]",
        ".srt",
    ) == [(-122.4001, 38.5001)]
    assert parse_sidecar_gps_points_text(
        "time,latitude,longitude\n0,38.5,-122.4\n",
        ".csv",
    ) == [(-122.4, 38.5)]
    assert parse_sidecar_gps_points_text(
        '<gpx><trk><trkseg><trkpt lat="38.51" lon="-122.41" /></trkseg></trk></gpx>',
        ".gpx",
    ) == [(-122.41, 38.51)]
    assert parse_sidecar_gps_points_text(
        (
            "1\t601829.982736\t[2401]\t-45,N\t-27,E\t81,V\t"
            "38.45976033,Lat\t-122.89327743,Lon\t60.683,Ellh\t"
            "0.019225, 0.016488, 0.041682\t50,Q\n"
        ),
        ".mrk",
    ) == [(-122.89327743, 38.45976033)]
    assert (
        parse_sidecar_gps_points_text(
            "0.019225, 0.016488, 0.041682\n",
            ".mrk",
        )
        == []
    )
    assert (
        parse_sidecar_gps_points_text(
            "0.019225, 0.016488, 0.041682\n",
            ".nav",
        )
        == []
    )
    assert (
        parse_sidecar_gps_points_text(
            "time,lat,lon\n0,38.5,-122.4\n",
            ".csv",
        )
        == []
    )
    assert (
        parse_sidecar_gps_points_text(
            "[lat: 38.5001] [lon: -122.4001]",
            ".srt",
        )
        == []
    )


def test_parse_sidecar_altitudes_text_prefers_relative_height() -> None:
    """Sidecar parsing extracts altitude samples from DJI telemetry formats."""

    assert parse_sidecar_altitudes_text(
        (
            "[latitude: 38.5001] [longitude: -122.4001] "
            "[rel_alt: 32.4 abs_alt: 91.2]\n"
            "[latitude: 38.5002] [longitude: -122.4002] [abs_alt: 92.2]\n"
        ),
        ".srt",
    ) == [32.4, 92.2]
    assert parse_sidecar_altitudes_text(
        "time,latitude,longitude,relative_altitude\n0,38.5,-122.4,31.5\n",
        ".csv",
    ) == [31.5]
    assert parse_sidecar_altitudes_text(
        '<gpx><trkpt lat="38.51" lon="-122.41"><ele>45.6</ele></trkpt></gpx>',
        ".gpx",
    ) == [45.6]
    assert parse_sidecar_altitudes_text(
        (
            "1\t601829.982736\t[2401]\t-45,N\t-27,E\t81,V\t"
            "38.45976033,Lat\t-122.89327743,Lon\t60.683,Ellh\t"
            "59.125,HMSL\t50,Q\n"
        ),
        ".mrk",
    ) == [59.125]
