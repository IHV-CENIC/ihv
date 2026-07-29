"""Regression coverage for pre-upload sorted-prefix reconciliation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

from storage.scripts.preupload_reconcile_sorted import reconcile_sorted_prefix_moves


def test_reconcile_sorted_prefix_moves_uses_rclone_moveto(tmp_path: Path) -> None:
    """Applied sorted-prefix corrections are mirrored locally with rclone moves."""

    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    source = sorted_root / "H2/old/DJI_0001.JPG"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"image")
    mismatch_report = tmp_path / "sorted-media-mismatch-apply-report.json"
    mismatch_report.write_text(
        json.dumps(
            {
                "syncs": [
                    {
                        "status": "synced",
                        "source_uri": ("s3://ihv-cenic/IHV/SORTED/BLOCKS/H2/old/"),
                        "destination_uri": ("s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/new/"),
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    commands: list[list[str]] = []

    def fake_runner(command: Sequence[str]) -> None:
        commands.append(list(command))
        Path(command[2]).rename(Path(command[3]))

    rows, plan_counts = reconcile_sorted_prefix_moves(
        mismatch_report,
        sorted_root=sorted_root,
        quarantine_root=tmp_path / "quarantine/20260702T010203Z",
        bucket="ihv-cenic",
        plan_csv=tmp_path / "plan.csv",
        dry_run=False,
        rclone_bin="rclone",
        runner=fake_runner,
    )

    destination = sorted_root / "H4/new/DJI_0001.JPG"
    assert plan_counts == {"move": 1}
    assert [row.action for row in rows] == ["moved"]
    assert commands == [["rclone", "moveto", str(source), str(destination)]]
    assert destination.read_bytes() == b"image"
    assert not source.exists()
    assert "matched by applied S3 sorted-prefix correction" in (
        tmp_path / "plan.csv"
    ).read_text(encoding="utf-8")


def test_reconcile_sorted_prefix_moves_quarantines_existing_destination(
    tmp_path: Path,
) -> None:
    """Existing canonical files cause old sorted sources to be quarantined, not overwritten."""

    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    source = sorted_root / "H2/old/DJI_0001.JPG"
    destination = sorted_root / "H4/new/DJI_0001.JPG"
    source.parent.mkdir(parents=True)
    destination.parent.mkdir(parents=True)
    source.write_bytes(b"old")
    destination.write_bytes(b"canonical")
    mismatch_report = tmp_path / "sorted-media-mismatch-apply-report.json"
    mismatch_report.write_text(
        json.dumps(
            {
                "syncs": [
                    {
                        "status": "synced",
                        "source_uri": ("s3://ihv-cenic/IHV/SORTED/BLOCKS/H2/old/"),
                        "destination_uri": ("s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/new/"),
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    def fake_runner(command: Sequence[str]) -> None:
        Path(command[2]).rename(Path(command[3]))

    rows, _ = reconcile_sorted_prefix_moves(
        mismatch_report,
        sorted_root=sorted_root,
        quarantine_root=tmp_path / "quarantine/20260702T010203Z",
        bucket="ihv-cenic",
        plan_csv=tmp_path / "plan.csv",
        dry_run=False,
        rclone_bin="rclone",
        runner=fake_runner,
    )

    quarantine = tmp_path / "quarantine/20260702T010203Z/SORTED/BLOCKS/H2/old/DJI_0001.JPG"
    assert rows[0].destination == str(quarantine)
    assert rows[0].reason == (
        "sorted prefix source quarantined because destination already exists"
    )
    assert destination.read_bytes() == b"canonical"
    assert quarantine.read_bytes() == b"old"


def test_reconcile_sorted_prefix_moves_supports_creek_sibling_root(
    tmp_path: Path,
) -> None:
    """A reviewed CREEK correction moves out of BLOCKS under the SORTED parent."""

    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    source = sorted_root / "H4/set/DJI_0001.JPG"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"image")
    mismatch_report = tmp_path / "sorted-media-mismatch-apply-report.json"
    mismatch_report.write_text(
        json.dumps(
            {
                "syncs": [
                    {
                        "status": "synced",
                        "source_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/set/",
                        "destination_uri": "s3://ihv-cenic/IHV/SORTED/CREEK/set/",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    commands: list[list[str]] = []

    def fake_runner(command: Sequence[str]) -> None:
        commands.append(list(command))
        destination = Path(command[3])
        destination.parent.mkdir(parents=True, exist_ok=True)
        Path(command[2]).rename(destination)

    rows, plan_counts = reconcile_sorted_prefix_moves(
        mismatch_report,
        sorted_root=sorted_root,
        quarantine_root=tmp_path / "quarantine/20260702T010203Z",
        bucket="ihv-cenic",
        plan_csv=tmp_path / "plan.csv",
        dry_run=False,
        rclone_bin="rclone",
        runner=fake_runner,
    )

    destination = tmp_path / "IHV/SORTED/CREEK/set/DJI_0001.JPG"
    assert plan_counts == {"move": 1}
    assert [row.action for row in rows] == ["moved"]
    assert commands == [["rclone", "moveto", str(source), str(destination)]]
    assert destination.read_bytes() == b"image"
