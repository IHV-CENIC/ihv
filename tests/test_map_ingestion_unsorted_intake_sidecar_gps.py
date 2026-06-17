"""Tests for unsorted-intake sidecar GPS parsers."""

from __future__ import annotations

from map.ingestion.unsorted_intake_sidecar_gps import parse_sidecar_gps_points_text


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
