"""Tests for unsorted-intake sidecar GPS parsers."""

from __future__ import annotations

from inspect import signature

from ingestion.media import gps_metadata_summary
from ingestion.intake import unsorted_intake_sidecar_gps
from ingestion.intake.unsorted_intake_sidecar_gps import (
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


def test_sidecar_summary_uses_the_shared_file_contract_without_legacy_altitudes() -> None:
    """Sidecars share canonical fields without restoring a raw-altitude input."""

    assert not hasattr(unsorted_intake_sidecar_gps, "build_sidecar_gps_summary")
    assert not hasattr(unsorted_intake_sidecar_gps, "_build_sidecar_gps_summary")
    assert (
        unsorted_intake_sidecar_gps._gps_file_summary is gps_metadata_summary.gps_file_summary
    )
    parameters = signature(gps_metadata_summary.gps_file_summary).parameters
    assert "altitudes" not in parameters
    assert "altitude_sample" not in unsorted_intake_sidecar_gps.__dict__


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
        "IHV/SORTED/BLOCKS/H4/set/file.OBS",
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


def test_june_8_mini_sidecar_with_only_zero_coordinates_has_no_gps() -> None:
    """The 630 missing-GPS markers in this capture must not become spatial evidence."""

    text = "\n".join(
        f"{index}\n[latitude: 0.000000] [longitude: 0.000000]" for index in range(1, 631)
    )
    metadata = sidecar_gps_metadata(
        "ihv-cenic",
        "Mini/DJI_001 2026-06-08/DJI_20260608122112_0004.SRT",
        ".srt",
        None,
        100_000,
        True,
        lambda *_args: text,
    )

    assert metadata["parsed"] is True
    assert metadata["point_count"] == 0
    assert metadata["first_point"] is None
    assert metadata["last_point"] is None
    assert "points" not in metadata


def test_june_1_mini_sidecar_retains_valid_points_before_zero_dropout() -> None:
    """The 959 zero markers must not erase 5,476 earlier valid GPS rows."""

    valid = "[latitude: 38.500000] [longitude: -122.400000]"
    missing = "[latitude: 0.000000] [longitude: 0.000000]"
    text = "\n".join([valid] * 5_476 + [missing] * 959)
    metadata = sidecar_gps_metadata(
        "ihv-cenic",
        "Mini/2026-06-01/DJI_20260601125112_0006.SRT",
        ".srt",
        None,
        500_000,
        True,
        lambda *_args: text,
    )

    assert metadata["point_count"] == 5_476
    assert metadata["first_point"] == [-122.4, 38.5]
    assert metadata["last_point"] == [-122.4, 38.5]
    assert len(metadata["points"]) == 500
    assert all(point == [-122.4, 38.5] for point in metadata["points"])


def test_sidecar_parsers_reject_zero_pair_but_keep_single_zero_axis() -> None:
    """Reject only the missing-GPS sentinel across sidecar formats."""

    for extension, text in (
        (".srt", "[latitude: 0] [longitude: 0]\n[latitude: 38.5] [longitude: 0]"),
        (".csv", "latitude,longitude\n0,0\n38.5,0\n"),
        (".gpx", '<gpx><trkpt lat="0" lon="0"/><trkpt lat="38.5" lon="0"/></gpx>'),
        (".mrk", "0,Lat\t0,Lon\n38.5,Lat\t0,Lon\n"),
    ):
        assert parse_sidecar_gps_points_text(text, extension) == [(0.0, 38.5)]
