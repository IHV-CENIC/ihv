"""Tests for sorted-mismatch report prefix move loading."""

from __future__ import annotations

import json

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
                "source_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H2/",
                "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H4/",
            },
            bucket="ihv-cenic",
            root_prefix="IHV_UPLOAD/_sorted_data/BLOCKS/",
        )
        is None
    )
    assert (
        prefix_move_from_report_sync(
            {
                "status": "synced",
                "source_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H2/",
                "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H2/",
            },
            bucket="ihv-cenic",
            root_prefix="IHV_UPLOAD/_sorted_data/BLOCKS/",
        )
        is None
    )


def test_prefix_move_from_report_sync_returns_relative_prefixes() -> None:
    """Synced source and destination URIs become BLOCKS-relative prefixes."""

    prefix_move = prefix_move_from_report_sync(
        {
            "status": "synced",
            "source_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H2/old/",
            "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H4/new/",
        },
        bucket="ihv-cenic",
        root_prefix="IHV_UPLOAD/_sorted_data/BLOCKS/",
    )

    assert prefix_move == PrefixMove("H2/old", "H4/new")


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
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
                            "Cd/2025-12-15/mini/images/"
                        ),
                        "destination_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
                            "Ce/2025-12-15/mini/images/"
                        ),
                    },
                    {
                        "status": "synced",
                        "source_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
                            "Cd/2025-12-15/mini/images/"
                        ),
                        "destination_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"
                            "Ce/2025-12-15/mini/images/"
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
        root_prefix="IHV_UPLOAD/_sorted_data/BLOCKS/",
    )

    assert prefix_moves == [
        PrefixMove("Cd/2025-12-15/mini/images", "Ce/2025-12-15/mini/images")
    ]
