"""Tests for shared map-ingestion S3 URI normalization."""

from __future__ import annotations

import pytest

from map.ingestion import s3_paths
from map.ingestion.s3_paths import is_s3_uri, parse_s3_uri, s3_uri


@pytest.mark.parametrize(
    ("uri", "expected"),
    (
        ("s3://ihv-cenic/report.json", True),
        ("S3://ihv-cenic/report.json", False),
        (None, False),
    ),
)
def test_is_s3_uri_preserves_artifact_transport_classification(
    uri: str | None,
    expected: bool,
) -> None:
    """S3 transport callers should share the existing case-sensitive scheme contract."""

    assert is_s3_uri(uri) is expected


def test_parse_s3_uri_normalizes_prefixes_and_can_retain_a_listing_delimiter() -> None:
    """Generic S3 parsing should serve report and directory-listing callers directly."""

    assert parse_s3_uri(" s3://ihv-cenic/IHV/SORTED/BLOCKS/ ") == (
        "ihv-cenic",
        "IHV/SORTED/BLOCKS",
    )
    assert parse_s3_uri(
        "s3://ihv-cenic/IHV_UPLOAD/_watch/",
        preserve_trailing_slash=True,
    ) == ("ihv-cenic", "IHV_UPLOAD/_watch/")


@pytest.mark.parametrize("uri", ("bucket/prefix", "s3:///prefix"))
def test_parse_s3_uri_rejects_invalid_bucket_roots(uri: str) -> None:
    """A parser error should distinguish missing schemes from missing bucket names."""

    with pytest.raises(ValueError):
        parse_s3_uri(uri)


def test_s3_path_owner_exposes_only_uri_helpers() -> None:
    """URI construction and parsing should share one small public owner."""

    assert s3_uri("ihv-cenic", "IHV_UPLOAD/example.json") == (
        "s3://ihv-cenic/IHV_UPLOAD/example.json"
    )
    assert s3_paths.__all__ == ["is_s3_uri", "parse_s3_uri", "s3_uri"]
