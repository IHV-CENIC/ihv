"""Boundary regressions for map-ingestion Dagster environment configuration."""

from __future__ import annotations

from pathlib import Path

import pytest

from map.ingestion import dagster_config


def test_sorted_registration_uses_the_canonical_sorted_media_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unadvertised registration-only URI cannot diverge from sorted metadata."""

    monkeypatch.setenv("MAP_SORTED_MEDIA_URI", "s3://ihv-cenic/current-sorted/")
    monkeypatch.setenv("MAP_REGISTER_SORTED_MEDIA_URI", "s3://ihv-cenic/retired-override/")

    assert dagster_config.sorted_media_registration_defaults()["s3_uri"] == (
        "s3://ihv-cenic/current-sorted/"
    )
    assert "MAP_REGISTER_SORTED_MEDIA_URI" not in Path(dagster_config.__file__).read_text(
        encoding="utf-8"
    )
