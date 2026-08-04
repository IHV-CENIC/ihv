"""Regression coverage for pre-upload processed-unsorted reconciliation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

from storage.scripts.preupload_reconcile_unsorted import reconcile_processed_unsorted_sources
from storage.scripts.preupload_reconcile_unsorted_report import (
    ProcessedUnsortedSourcePlan,
    load_processed_unsorted_plans,
)


def test_processed_unsorted_report_plans_only_safe_completed_operations(
    tmp_path: Path,
) -> None:
    """Report planning groups safe completed operations without touching local files."""

    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "copied",
                        "source_key": "IHV_UPLOAD/_unsorted/I360/capture.insv",
                        "destination_key": "IHV/SORTED/BLOCKS/H4/capture.insv",
                    },
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/I360/capture.insv",
                        "destination_key": "IHV/SORTED/BLOCKS/../escape.insv",
                    },
                    {
                        "status": "failed",
                        "source_key": "IHV_UPLOAD/_unsorted/I360/failed.insv",
                    },
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/../escape.insv",
                    },
                    {
                        "status": "moved",
                        "source_key": "OTHER/_unsorted/I360/outside.insv",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    assert load_processed_unsorted_plans(copy_report, s3_prefix="IHV_UPLOAD") == (
        ProcessedUnsortedSourcePlan(
            source_relative=Path("_unsorted/I360/capture.insv"),
            destination_relatives=(Path("H4/capture.insv"), None),
        ),
    )


def test_reconcile_processed_unsorted_sources_moves_to_reported_destination(
    tmp_path: Path,
) -> None:
    """Processed unsorted sources are mirrored into the reported local sorted path."""

    local_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    source = local_root / "_unsorted/I360/VID_20260625_120935_00_001.insv"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"video")
    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "moved",
                        "source_key": (
                            "IHV_UPLOAD/_unsorted/I360/VID_20260625_120935_00_001.insv"
                        ),
                        "destination_key": (
                            "IHV/SORTED/BLOCKS/H4/2026-06-25/i360/VID_20260625_120935_00_001.insv"
                        ),
                    },
                    {
                        "status": "failed",
                        "source_key": "IHV_UPLOAD/_unsorted/I360/failed.insv",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    commands: list[list[str]] = []

    def fake_runner(command: Sequence[str]) -> None:
        commands.append(list(command))
        Path(command[2]).rename(Path(command[3]))

    rows = reconcile_processed_unsorted_sources(
        copy_report,
        local_root=local_root,
        sorted_root=sorted_root,
        quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE",
        conflict_quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE/20260702T010203Z",
        s3_prefix="IHV_UPLOAD",
        dry_run=False,
        rclone_bin="rclone",
        runner=fake_runner,
    )

    destination = sorted_root / "H4/2026-06-25/i360/"
    destination /= "VID_20260625_120935_00_001.insv"
    assert [row.action for row in rows] == ["moved"]
    assert commands == [["rclone", "moveto", str(source), str(destination)]]
    assert not source.exists()
    assert destination.read_bytes() == b"video"


def test_reconcile_processed_unsorted_sources_drains_historical_quarantine(
    tmp_path: Path,
) -> None:
    """Historical quarantine copies move to canonical storage instead of accumulating."""

    local_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    quarantined = (
        tmp_path / "IHV-UPLOAD-QUARANTINE/20260702T010203Z/_unsorted/I360/" / "capture.insv"
    )
    quarantined.parent.mkdir(parents=True)
    quarantined.write_bytes(b"video")
    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/I360/capture.insv",
                        "destination_key": "IHV/SORTED/BLOCKS/H4/capture.insv",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    def fake_runner(command: Sequence[str]) -> None:
        Path(command[2]).rename(Path(command[3]))

    rows = reconcile_processed_unsorted_sources(
        copy_report,
        local_root=local_root,
        sorted_root=sorted_root,
        quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE",
        conflict_quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE/20260713T010203Z",
        s3_prefix="IHV_UPLOAD",
        dry_run=False,
        rclone_bin="rclone",
        runner=fake_runner,
    )

    destination = sorted_root / "H4/capture.insv"
    assert [row.action for row in rows] == ["moved"]
    assert destination.read_bytes() == b"video"
    assert not quarantined.exists()


def test_reconcile_processed_unsorted_sources_removes_identical_duplicate(
    tmp_path: Path,
) -> None:
    """A source duplicate is removed only after canonical local bytes match exactly."""

    local_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    source = local_root / "_unsorted/I360/capture.insv"
    destination = sorted_root / "H4/capture.insv"
    source.parent.mkdir(parents=True)
    destination.parent.mkdir(parents=True)
    source.write_bytes(b"same")
    destination.write_bytes(b"same")
    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/I360/capture.insv",
                        "destination_key": "IHV/SORTED/BLOCKS/H4/capture.insv",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    rows = reconcile_processed_unsorted_sources(
        copy_report,
        local_root=local_root,
        sorted_root=sorted_root,
        quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE",
        conflict_quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE/20260713T010203Z",
        s3_prefix="IHV_UPLOAD",
        dry_run=False,
        rclone_bin="rclone",
        runner=lambda _command: None,
    )

    assert [row.action for row in rows] == ["duplicate_removed"]
    assert not source.exists()
    assert destination.read_bytes() == b"same"


def test_reconcile_processed_unsorted_sources_recognizes_existing_destination(
    tmp_path: Path,
) -> None:
    """An existing canonical destination is already reconciled when the source is absent."""

    local_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    destination = sorted_root / "H4/capture.insv"
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"canonical")
    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/I360/capture.insv",
                        "destination_key": "IHV/SORTED/BLOCKS/H4/capture.insv",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    rows = reconcile_processed_unsorted_sources(
        copy_report,
        local_root=local_root,
        sorted_root=sorted_root,
        quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE",
        conflict_quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE/20260713T010203Z",
        s3_prefix="IHV_UPLOAD",
        dry_run=False,
        rclone_bin="rclone",
        runner=lambda _command: None,
    )

    assert [row.action for row in rows] == ["already_reconciled"]
    assert destination.read_bytes() == b"canonical"


def test_reconcile_processed_unsorted_sources_quarantines_conflicting_destination(
    tmp_path: Path,
) -> None:
    """Different local bytes are quarantined instead of overwriting canonical storage."""

    local_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    source = local_root / "_unsorted/I360/capture.insv"
    destination = sorted_root / "H4/capture.insv"
    source.parent.mkdir(parents=True)
    destination.parent.mkdir(parents=True)
    source.write_bytes(b"new")
    destination.write_bytes(b"existing")
    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/I360/capture.insv",
                        "destination_key": "IHV/SORTED/BLOCKS/H4/capture.insv",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    def fake_runner(command: Sequence[str]) -> None:
        Path(command[2]).rename(Path(command[3]))

    rows = reconcile_processed_unsorted_sources(
        copy_report,
        local_root=local_root,
        sorted_root=sorted_root,
        quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE",
        conflict_quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE/20260713T010203Z",
        s3_prefix="IHV_UPLOAD",
        dry_run=False,
        rclone_bin="rclone",
        runner=fake_runner,
    )

    quarantine = (
        tmp_path / "IHV-UPLOAD-QUARANTINE/20260713T010203Z/_unsorted/I360/capture.insv"
    )
    assert [row.action for row in rows] == ["moved"]
    assert destination.read_bytes() == b"existing"
    assert quarantine.read_bytes() == b"new"
    assert not source.exists()
