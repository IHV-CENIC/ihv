"""Tests for sorted-mismatch report prefix move loading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from storage.scripts.align_local_sorted_to_s3_report import (
    PrefixMove,
    load_prefix_moves_from_report,
    prefix_move_from_report_sync,
)


REPORT_PARSER = (
    Path(__file__).parents[1] / "storage/scripts/align_local_sorted_to_s3_report.py"
)


def test_prefix_move_from_report_sync_filters_non_moves() -> None:
    """Skipped sync rows and no-op prefix moves are ignored."""

    assert (
        prefix_move_from_report_sync(
            {
                "status": "skipped",
                "source_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H2/",
                "destination_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/",
            },
            bucket="ihv-cenic",
            root_prefix="IHV/SORTED/BLOCKS/",
        )
        is None
    )
    assert (
        prefix_move_from_report_sync(
            {
                "status": "synced",
                "source_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H2/",
                "destination_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H2/",
            },
            bucket="ihv-cenic",
            root_prefix="IHV/SORTED/BLOCKS/",
        )
        is None
    )


def test_prefix_move_from_report_sync_returns_relative_prefixes() -> None:
    """Synced source and destination URIs become BLOCKS-relative prefixes."""

    prefix_move = prefix_move_from_report_sync(
        {
            "status": "synced",
            "source_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H2/old/",
            "destination_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/new/",
        },
        bucket="ihv-cenic",
        root_prefix="IHV/SORTED/BLOCKS/",
    )

    assert prefix_move == PrefixMove("H2/old", "H4/new")


def test_prefix_move_from_report_sync_supports_creek_sibling_root() -> None:
    """A CREEK correction should cross from BLOCKS into its SORTED sibling."""

    prefix_move = prefix_move_from_report_sync(
        {
            "status": "synced",
            "source_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/set/",
            "destination_uri": "s3://ihv-cenic/IHV/SORTED/CREEK/set/",
        },
        bucket="ihv-cenic",
        root_prefix="IHV/SORTED/",
    )

    assert prefix_move == PrefixMove("BLOCKS/H4/set", "CREEK/set")


@pytest.mark.parametrize(
    "destination_uri",
    [
        "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/Ce/",
        "s3://ihv-cenic/IHV/SORTED/BLOCKS/Ce/",
    ],
)
def test_prefix_move_from_report_sync_rejects_noncanonical_source(
    destination_uri: str,
) -> None:
    """Every completed move must originate inside the configured canonical root."""

    with pytest.raises(ValueError, match="outside sorted root"):
        prefix_move_from_report_sync(
            {
                "status": "synced",
                "source_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/Cd/",
                "destination_uri": destination_uri,
            },
            bucket="ihv-cenic",
            root_prefix="IHV/SORTED/BLOCKS/",
        )


def test_report_parser_source_has_no_retired_prefix_contract() -> None:
    """The report parser must not recognize the superseded sorted prefix."""

    source = REPORT_PARSER.read_text(encoding="utf-8")

    assert "IHV_UPLOAD/_sorted_data" not in source
    assert "RETIRED_SORTED_PREFIX" not in source


def test_load_prefix_moves_from_report_deduplicates_synced_prefixes(tmp_path) -> None:
    """Repeated report sync rows produce one prefix move in first-seen order."""

    report = tmp_path / "report.json"
    report.write_text(
        json.dumps(
            {
                "syncs": [
                    {
                        "status": "synced",
                        "source_uri": (
                            "s3://ihv-cenic/IHV/SORTED/BLOCKS/Cd/2025-12-15/mini/images/"
                        ),
                        "destination_uri": (
                            "s3://ihv-cenic/IHV/SORTED/BLOCKS/Ce/2025-12-15/mini/images/"
                        ),
                    },
                    {
                        "status": "synced",
                        "source_uri": (
                            "s3://ihv-cenic/IHV/SORTED/BLOCKS/Cd/2025-12-15/mini/images/"
                        ),
                        "destination_uri": (
                            "s3://ihv-cenic/IHV/SORTED/BLOCKS/Ce/2025-12-15/mini/images/"
                        ),
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    prefix_moves = load_prefix_moves_from_report(
        report,
        bucket="ihv-cenic",
        root_prefix="IHV/SORTED/BLOCKS/",
    )

    assert prefix_moves == [
        PrefixMove("Cd/2025-12-15/mini/images", "Ce/2025-12-15/mini/images")
    ]
