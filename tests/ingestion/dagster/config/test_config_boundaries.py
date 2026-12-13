"""Boundary regressions for map-ingestion Dagster environment configuration."""

from __future__ import annotations

from pathlib import Path

import pytest
from ingestion.dagster.unsorted import media_defaults as unsorted_media_defaults

from ingestion.dagster.sorted import media_defaults as sorted_media_defaults


def test_sorted_registration_uses_the_canonical_sorted_media_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unadvertised registration-only URI cannot diverge from sorted metadata."""

    monkeypatch.setenv("MAP_SORTED_MEDIA_URI", "s3://ihv-cenic/current-sorted/")
    monkeypatch.setenv("MAP_REGISTER_SORTED_MEDIA_URI", "s3://ihv-cenic/retired-override/")

    assert sorted_media_defaults.sorted_media_registration_defaults()["s3_uri"] == (
        "s3://ihv-cenic/current-sorted/"
    )
    assert "MAP_REGISTER_SORTED_MEDIA_URI" not in Path(
        sorted_media_defaults.__file__
    ).read_text(encoding="utf-8")


def test_embedded_gps_defaults_keep_unsorted_and_sorted_environment_scopes_distinct(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Shared defaults must retain each workflow's own environment-variable contract."""

    monkeypatch.setenv("MAP_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT", "false")
    monkeypatch.setenv("MAP_UNSORTED_MAX_EMBEDDED_GPS_MEDIA_BYTES", "123")
    monkeypatch.setenv("MAP_UNSORTED_EMBEDDED_GPS_CACHE_ROOT", "s3://ihv-cenic/unsorted-cache")
    monkeypatch.setenv("MAP_SORTED_MEDIA_PARSE_EMBEDDED_GPS_CONTENT", "true")
    monkeypatch.setenv("MAP_SORTED_MEDIA_MAX_EMBEDDED_GPS_MEDIA_BYTES", "456")
    monkeypatch.setenv(
        "MAP_SORTED_MEDIA_EMBEDDED_GPS_CACHE_ROOT", "s3://ihv-cenic/sorted-cache"
    )

    unsorted = unsorted_media_defaults.unsorted_media_intake_defaults()
    sorted_metadata = sorted_media_defaults.sorted_media_metadata_defaults()

    assert unsorted["parse_embedded_gps_content"] is False
    assert unsorted["max_embedded_gps_media_bytes"] == 123
    assert unsorted["embedded_gps_cache_root"] == "s3://ihv-cenic/unsorted-cache"
    assert sorted_metadata["parse_embedded_gps_content"] is True
    assert sorted_metadata["max_embedded_gps_media_bytes"] == 456
    assert sorted_metadata["embedded_gps_cache_root"] == "s3://ihv-cenic/sorted-cache"
