"""Tests for unsorted-intake sidecar GPS parsers."""

from __future__ import annotations

from map.ingestion.unsorted_intake_sidecar_gps import (
    parse_sidecar_altitudes_text,
    parse_sidecar_gps_points_text,
    sidecar_gps_metadata,
)


def test_sidecar_gps_metadata_loads_and_serializes_supported_sidecars() -> None:
    """Sidecar GPS owner loads content, parses points, and attaches altitude summaries."""

    seen: list[tuple[str, str, str | None, int]] = []

    def loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        seen.append((bucket, key, endpoint_url, max_bytes))
        return (
            "[latitude: 38.5001] [longitude: -122.4001] [rel_alt: 32.4]\n"
            "[latitude: 38.5002] [longitude: -122.4002] [rel_alt: 32.6]\n"
        )

    metadata = sidecar_gps_metadata(
        "ihv-cenic",
        "IHV_UPLOAD/_unsorted/Mini/set/file.SRT",
        ".srt",
        "https://s3.local",
        4096,
        True,
        loader,
    )

    assert seen == [
        (
            "ihv-cenic",
            "IHV_UPLOAD/_unsorted/Mini/set/file.SRT",
            "https://s3.local",
            4096,
        )
    ]
    assert metadata["parsed"] is True
    assert metadata["point_count"] == 2
    assert metadata["points"] == [[-122.4001, 38.5001], [-122.4002, 38.5002]]
    assert metadata["altitude_count"] == 2
    assert metadata["altitude_reference"] == "relative"
    assert metadata["altitude_reference_counts"] == {"relative": 2}
    assert metadata["altitude_tag_counts"] == {"rel_alt": 2}
    assert metadata["average_altitude_m"] == 32.5


def test_sidecar_gps_metadata_samples_serialized_points_across_full_stream() -> None:
    """Bounded sidecar point serialization should preserve the first and last points."""

    text = "\n".join(
        f"[latitude: {38 + index / 10000:.4f}] [longitude: {-122 - index / 10000:.4f}]"
        for index in range(600)
    )

    metadata = sidecar_gps_metadata(
        "ihv-cenic",
        "IHV_UPLOAD/_unsorted/Mini/set/file.SRT",
        ".srt",
        None,
        20000,
        True,
        lambda *_args: text,
    )

    assert metadata["point_count"] == 600
    assert len(metadata["points"]) == 500
    assert metadata["points"][0] == [-122.0, 38.0]
    assert metadata["points"][-1] == [-122.0599, 38.0599]


def test_sidecar_gps_metadata_skips_unparseable_sidecars_without_loading() -> None:
    """Known binary sidecars get a status record without reading object content."""

    def unexpected_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        raise AssertionError("unparseable sidecars should not be loaded")

    assert sidecar_gps_metadata(
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/set/file.OBS",
        ".obs",
        None,
        4096,
        True,
        unexpected_loader,
    ) == {
        "parsed": False,
        "reason": "unsupported GPS sidecar text extension",
        "point_count": 0,
    }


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
