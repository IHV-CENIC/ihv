"""Tests for the sorted-prefix plan of the pre-upload reconciler."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from storage.scripts.preupload import preupload_reconcile_sorted_plan as plan_owner
from storage.scripts.preupload.preupload_reconcile_sorted_plan import (
    MovePlan,
    ObjectEntry,
    PrefixMove,
    action_counts,
    list_local_entries,
    load_prefix_moves_from_report,
    matching_prefix_move,
    plan_prefix_alignment,
    prefix_move_from_report_sync,
    s3_uri_to_relative_prefix,
    write_plan_csv,
)


REPO_ROOT = Path(__file__).parents[4]
REPORT_PARSER = REPO_ROOT / "storage/scripts/preupload/preupload_reconcile_sorted_plan.py"


def test_plan_owner_exposes_the_complete_plan_surface() -> None:
    """One module owns the report input, inventory, planning, and plan audit output."""

    assert plan_owner.__all__ == [
        "PLAN_ACTION",
        "MovePlan",
        "ObjectEntry",
        "PrefixMove",
        "action_counts",
        "list_local_entries",
        "load_prefix_moves_from_report",
        "matching_prefix_move",
        "plan_prefix_alignment",
        "prefix_move_from_report_sync",
        "s3_uri_to_relative_prefix",
        "write_plan_csv",
    ]
    assert MovePlan.__module__ == plan_owner.__name__


def test_retired_alignment_modules_stay_removed() -> None:
    """The manual alignment command and its per-concern modules do not come back."""

    scripts = REPO_ROOT / "storage/scripts"
    assert sorted(path.name for path in scripts.glob("align_local_sorted_to_s3*.py")) == []


def test_local_inventory_includes_block_and_non_block_sorted_folders(tmp_path: Path) -> None:
    """CREEK and OFFICE are peers of BLOCKS, and ignored system files stay out."""

    sorted_root = tmp_path / "IHV/SORTED"
    for relative_path in (
        "BLOCKS/H4/set/image.jpg",
        "BLOCKS/H4/set/.DS_Store",
        "CREEK/set/creek.jpg",
        "OFFICE/set/office.jpg",
    ):
        path = sorted_root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"image")

    assert sorted(list_local_entries(sorted_root), key=lambda entry: entry.relative_path) == [
        ObjectEntry("BLOCKS/H4/set/image.jpg"),
        ObjectEntry("CREEK/set/creek.jpg"),
        ObjectEntry("OFFICE/set/office.jpg"),
    ]


def test_matching_prefix_move_respects_path_boundaries() -> None:
    """Prefix moves should match full path segments, not same-prefix siblings."""

    prefix_moves = [PrefixMove("Cd/2025-12-15/mini/images", "Ce/2025-12-15/mini/images")]

    assert matching_prefix_move("Cd/2025-12-15/mini/images/DJI_0001.JPG", prefix_moves)
    assert (
        matching_prefix_move(
            "Cd/2025-12-15/mini/images-extra/DJI_0001.JPG",
            prefix_moves,
        )
        is None
    )


def test_prefix_move_planning_rewrites_paths_under_a_moved_prefix() -> None:
    """Rewrite each entry under a renamed prefix and keep the rest of its path."""

    entries = [ObjectEntry("Cd/2025-12-15/mini/images/DJI_0001.JPG")]
    prefix_moves = [PrefixMove("Cd/2025-12-15/mini/images", "Ce/2025-12-15/mini/images")]

    [plan] = plan_prefix_alignment(Path("."), entries, prefix_moves)

    assert plan.source.as_posix() == "Cd/2025-12-15/mini/images/DJI_0001.JPG"
    assert plan.destination.as_posix() == "Ce/2025-12-15/mini/images/DJI_0001.JPG"


def test_plan_csv_and_action_counts_preserve_audit_contract(tmp_path: Path) -> None:
    """The plan audit keeps its CSV columns and its move count for the reconcile report."""

    plans = [
        MovePlan(Path("old.jpg"), Path("new.jpg"), "matched", "new.jpg"),
        MovePlan(Path("third.jpg"), Path("final.jpg"), "matched", "final.jpg"),
    ]
    output = tmp_path / "reports" / "plan.csv"

    write_plan_csv(output, plans)

    assert action_counts(plans) == {"move": 2}
    assert action_counts([]) == {}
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
