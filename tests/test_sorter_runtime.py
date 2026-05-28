"""Regression test for the sorter runtime re-export surface."""

from __future__ import annotations

from ihv_sorter.runtime import parse_s3_uri


def test_sorter_runtime_reexports_parse_s3_uri() -> None:
    """Sorter runtime should keep exposing the shared S3 URI parser."""

    assert parse_s3_uri("s3://ihv-cenic/IHV_UPLOAD/_unsorted/") == (
        "ihv-cenic",
        "IHV_UPLOAD/_unsorted",
    )