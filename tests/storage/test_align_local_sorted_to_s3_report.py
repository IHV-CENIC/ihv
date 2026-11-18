"""Tests for sorted-mismatch report prefix move loading."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from storage.scripts import align_local_sorted_to_s3_report as report_owner
from storage.scripts.align_local_sorted_to_s3_contracts import MovePlan
from storage.scripts.align_local_sorted_to_s3_report import (
    PrefixMove,
    action_counts,
    load_prefix_moves_from_report,
    prefix_move_from_report_sync,
    s3_uri_to_relative_prefix,
    write_plan_csv,
)


REPORT_PARSER = (
    Path(__file__).parents[2] / "storage/scripts/align_local_sorted_to_s3_report.py"
)


def test_report_owner_exposes_prefix_input_and_plan_output_operations() -> None:
    """The report owner publishes its complete direct input and audit-output surface."""

    assert report_owner.__all__ == [
        "PrefixMove",
        "action_counts",
        "load_prefix_moves_from_report",
        "prefix_move_from_report_sync",
        "s3_uri_to_relative_prefix",
        "write_plan_csv",
    ]
    assert "MovePlan" not in report_owner.__dict__


def test_plan_csv_and_action_counts_preserve_audit_contract(tmp_path: Path) -> None:
    """Moved audit helpers retain stable counts, columns, and empty-value rendering."""

    plans = [
        MovePlan("move", Path("old.jpg"), Path("new.jpg"), "matched", "new.jpg"),
        MovePlan("unmatched", Path("other.jpg"), None, "no unique S3 target"),
        MovePlan("move", Path("third.jpg"), Path("final.jpg"), "matched", "final.jpg"),
    ]
    output = tmp_path / "reports" / "plan.csv"

    write_plan_csv(output, plans)

    assert action_counts(plans) == {"move": 2, "unmatched": 1}
    with output.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows == [
        {
            "action": "move",
            "source": "old.jpg",
            "destination": "new.jpg",
            "reason": "matched",
            "s3_relative_path": "new.jpg",
        },
        {
            "action": "unmatched",
            "source": "other.jpg",
            "destination": "",
            "reason": "no unique S3 target",
            "s3_relative_path": "",
        },
        {
            "action": "move",
            "source": "third.jpg",
            "destination": "final.jpg",
            "reason": "matched",
            "s3_relative_path": "final.jpg",
        },
    ]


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


def test_relative_prefix_uses_canonical_s3_normalization() -> None:
    """Shared parsing normalizes the scheme and redundant leading key separators."""

    assert (
        s3_uri_to_relative_prefix(
            "S3://ihv-cenic//IHV/SORTED/BLOCKS/H4/new/",
            bucket="ihv-cenic",
            root_prefix="IHV/SORTED/BLOCKS/",
        )
        == "H4/new"
    )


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
    assert 'removeprefix("s3://")' not in source
    assert "_parse_s3_uri" in source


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
