"""Regression coverage for the canonical operational S3 URI parser."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.s3_uri import parse_s3_uri


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_parse_s3_uri_normalizes_common_operational_inputs() -> None:
    """One owner normalizes the inputs used by map, GIS, sorter, and storage callers."""

    assert parse_s3_uri(" S3://ihv-cenic//IHV_UPLOAD/_unsorted/ ") == (
        "ihv-cenic",
        "IHV_UPLOAD/_unsorted",
    )
    assert parse_s3_uri(
        "s3://ihv-cenic/IHV_UPLOAD/_watch/",
        preserve_trailing_slash=True,
    ) == ("ihv-cenic", "IHV_UPLOAD/_watch/")


@pytest.mark.parametrize("uri", ("bucket/prefix", "s3:///prefix"))
def test_parse_s3_uri_rejects_missing_scheme_or_bucket(uri: str) -> None:
    """Malformed input fails before an operational caller reaches an S3 client."""

    with pytest.raises(ValueError):
        parse_s3_uri(uri)


def test_operational_modules_do_not_restore_local_s3_uri_parsers() -> None:
    """Keep the direct parser owner from regressing into per-subsystem facades."""

    for relative_path in (
        "map/ingestion/s3_paths.py",
        "scripts/ihv_sorter/runtime_s3.py",
        "GIS/scripts/ugcs_route_sources.py",
        "storage/scripts/align_local_sorted_to_s3_inventory.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "def parse_s3_uri" not in source
