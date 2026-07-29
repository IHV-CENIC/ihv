"""Tests for sorted-mismatch report prefix move loading."""

from __future__ import annotations

import json

import pytest

from storage.scripts.align_local_sorted_to_s3_report import (
    PrefixMove,
    load_prefix_moves_from_report,
    prefix_move_from_report_sync,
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


def test_prefix_move_from_report_sync_ignores_wholly_retired_legacy_rows() -> None:
    """A historical report cannot block the canonical sorted-tree uploader."""

    assert (
        prefix_move_from_report_sync(
            {
                "status": "synced",
                "source_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/Cd/",
                "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/Ce/",
            },
            bucket="ihv-cenic",
            root_prefix="IHV/SORTED/BLOCKS/",
        )
        is None
    )

    with pytest.raises(ValueError, match="outside sorted root"):
        prefix_move_from_report_sync(
            {
                "status": "synced",
                "source_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/Cd/",
                "destination_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/Ce/",
            },
            bucket="ihv-cenic",
            root_prefix="IHV/SORTED/BLOCKS/",
        )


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
