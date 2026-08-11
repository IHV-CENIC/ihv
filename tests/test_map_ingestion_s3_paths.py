"""Tests for shared map-ingestion S3 URI normalization."""

from __future__ import annotations

import pytest

from map.ingestion import s3_paths
from map.ingestion.s3_paths import is_s3_uri, s3_uri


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


def test_map_s3_path_owner_keeps_only_classification_and_construction() -> None:
    """Classification and construction remain the only map-local URI helpers."""

    assert s3_uri("ihv-cenic", "IHV_UPLOAD/example.json") == (
        "s3://ihv-cenic/IHV_UPLOAD/example.json"
    )
    assert s3_paths.__all__ == ["is_s3_uri", "s3_uri"]
