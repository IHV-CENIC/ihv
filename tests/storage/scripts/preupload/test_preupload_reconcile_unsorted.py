"""Regression coverage for pre-upload processed-unsorted reconciliation."""

from __future__ import annotations

import json
from pathlib import Path

from storage.scripts.preupload.preupload_reconcile_rclone import CommandRunner
from storage.scripts.preupload.preupload_reconcile_unsorted_execution import (
    ProcessedUnsortedExecutionContext,
    execute_processed_unsorted_plans,
)
from storage.scripts.preupload.preupload_reconcile_unsorted_report import (
    ProcessedUnsortedSourcePlan,
    load_processed_unsorted_plans,
)
from tests.support.subprocess_test_support import RecordingRcloneMoveRunner


def _execution_context(
    tmp_path: Path,
    *,
    local_root: Path,
    sorted_root: Path,
    runner: CommandRunner,
) -> ProcessedUnsortedExecutionContext:
    """Return direct processed-source execution settings for one filesystem test."""

    return ProcessedUnsortedExecutionContext(
        local_root=local_root,
        sorted_root=sorted_root,
        quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE",
        conflict_quarantine_root=(tmp_path / "IHV-UPLOAD-QUARANTINE/20260713T010203Z"),
        dry_run=False,
        rclone_bin="rclone",
        runner=runner,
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


def test_execute_processed_unsorted_plans_moves_to_reported_destination(
    tmp_path: Path,
) -> None:
    """Processed unsorted sources are mirrored into the reported local sorted path."""

    local_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    source = local_root / "_unsorted/I360/VID_20260625_120935_00_001.insv"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"video")
    runner = RecordingRcloneMoveRunner()

    rows = execute_processed_unsorted_plans(
        (
            ProcessedUnsortedSourcePlan(
                source_relative=Path("_unsorted/I360/VID_20260625_120935_00_001.insv"),
                destination_relatives=(
                    Path("H4/2026-06-25/i360/VID_20260625_120935_00_001.insv"),
                ),
            ),
        ),
        _execution_context(
            tmp_path,
            local_root=local_root,
            sorted_root=sorted_root,
            runner=runner,
        ),
    )

    destination = sorted_root / "H4/2026-06-25/i360/"
    destination /= "VID_20260625_120935_00_001.insv"
    assert [row.action for row in rows] == ["moved"]
    assert runner.calls == [["rclone", "moveto", str(source), str(destination)]]
    assert not source.exists()
    assert destination.read_bytes() == b"video"


def test_execute_processed_unsorted_plans_drains_historical_quarantine(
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

    runner = RecordingRcloneMoveRunner()

    rows = execute_processed_unsorted_plans(
        (
            ProcessedUnsortedSourcePlan(
                source_relative=Path("_unsorted/I360/capture.insv"),
                destination_relatives=(Path("H4/capture.insv"),),
            ),
        ),
        _execution_context(
            tmp_path,
            local_root=local_root,
            sorted_root=sorted_root,
            runner=runner,
        ),
    )

    destination = sorted_root / "H4/capture.insv"
    assert [row.action for row in rows] == ["moved"]
    assert destination.read_bytes() == b"video"
    assert not quarantined.exists()


def test_execute_processed_unsorted_plans_removes_identical_duplicate(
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

    rows = execute_processed_unsorted_plans(
        (
            ProcessedUnsortedSourcePlan(
                source_relative=Path("_unsorted/I360/capture.insv"),
                destination_relatives=(Path("H4/capture.insv"),),
            ),
        ),
        _execution_context(
            tmp_path,
            local_root=local_root,
            sorted_root=sorted_root,
            runner=lambda _command: None,
        ),
    )

    assert [row.action for row in rows] == ["duplicate_removed"]
    assert not source.exists()
    assert destination.read_bytes() == b"same"


def test_execute_processed_unsorted_plans_recognizes_existing_destination(
    tmp_path: Path,
) -> None:
    """An existing canonical destination is already reconciled when the source is absent."""

    local_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    destination = sorted_root / "H4/capture.insv"
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"canonical")

    rows = execute_processed_unsorted_plans(
        (
            ProcessedUnsortedSourcePlan(
                source_relative=Path("_unsorted/I360/capture.insv"),
                destination_relatives=(Path("H4/capture.insv"),),
            ),
        ),
        _execution_context(
            tmp_path,
            local_root=local_root,
            sorted_root=sorted_root,
            runner=lambda _command: None,
        ),
    )

    assert [row.action for row in rows] == ["already_reconciled"]
    assert destination.read_bytes() == b"canonical"


def test_execute_processed_unsorted_plans_quarantines_conflicting_destination(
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

    runner = RecordingRcloneMoveRunner()

    rows = execute_processed_unsorted_plans(
        (
            ProcessedUnsortedSourcePlan(
                source_relative=Path("_unsorted/I360/capture.insv"),
                destination_relatives=(Path("H4/capture.insv"),),
            ),
        ),
        _execution_context(
            tmp_path,
            local_root=local_root,
            sorted_root=sorted_root,
            runner=runner,
        ),
    )

    quarantine = (
        tmp_path / "IHV-UPLOAD-QUARANTINE/20260713T010203Z/_unsorted/I360/capture.insv"
    )
    assert [row.action for row in rows] == ["moved"]
    assert destination.read_bytes() == b"existing"
    assert quarantine.read_bytes() == b"new"
    assert not source.exists()


def test_no_gps_move_reconciles_inside_upload_root_and_is_idempotent(tmp_path: Path) -> None:
    """Manual backlog moves survive the next nightly upload without source resurrection."""
    local_root = tmp_path / "IHV-UPLOAD"
    source = local_root / "_unsorted/a7cr/image.ARW"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"raw capture")
    relative = "_unsorted/NO_GPS/2026-08-06/a7cr/set/image.ARW"
    report = tmp_path / "copy.json"
    report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/a7cr/image.ARW",
                        "destination_key": "IHV_UPLOAD/" + relative,
                    }
                ]
            }
        )
    )
    plans = load_processed_unsorted_plans(report, s3_prefix="IHV_UPLOAD")
    runner = RecordingRcloneMoveRunner()
    context = _execution_context(
        tmp_path, local_root=local_root, sorted_root=tmp_path / "sorted", runner=runner
    )
    execute_processed_unsorted_plans(plans, context)
    assert not source.exists()
    assert (local_root / relative).read_bytes() == b"raw capture"
    assert execute_processed_unsorted_plans(plans, context)[0].action == "already_reconciled"


def test_misc_move_reconciles_inside_upload_root_and_is_idempotent(tmp_path: Path) -> None:
    """A completed move to `_misc/` retires the local unsorted path before the next upload."""
    local_root = tmp_path / "IHV-UPLOAD"
    source = local_root / "_unsorted/deck.pptx"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"presentation")
    relative = "_misc/presentations/deck.pptx"
    report = tmp_path / "copy.json"
    report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/deck.pptx",
                        "destination_key": "IHV_UPLOAD/" + relative,
                    }
                ]
            }
        )
    )
    plans = load_processed_unsorted_plans(report, s3_prefix="IHV_UPLOAD")
    assert plans == (
        ProcessedUnsortedSourcePlan(
            Path("_unsorted/deck.pptx"), (Path(relative),), destination_root="upload"
        ),
    )
    context = _execution_context(
        tmp_path,
        local_root=local_root,
        sorted_root=tmp_path / "sorted",
        runner=RecordingRcloneMoveRunner(),
    )
    rows = execute_processed_unsorted_plans(plans, context)
    assert [row.action for row in rows] == ["moved"]
    assert not source.exists()
    assert (local_root / relative).read_bytes() == b"presentation"
    assert not (tmp_path / "IHV-UPLOAD-QUARANTINE").exists()
    assert execute_processed_unsorted_plans(plans, context)[0].action == "already_reconciled"


def test_office_report_moves_to_archive_and_repeats_safely(tmp_path: Path) -> None:
    """An OFFICE ledger entry moves into the archive sibling and never into quarantine."""

    local_root = tmp_path / "IHV-UPLOAD"
    source = local_root / "_unsorted/mini/photo.JPG"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"office capture")
    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/mini/photo.JPG",
                        "destination_key": "IHV/SORTED/OFFICE/2026-01-14/mini/set/photo.JPG",
                    }
                ]
            }
        )
    )
    plans = load_processed_unsorted_plans(report, s3_prefix="IHV_UPLOAD")
    assert plans[0].destination_root == "archive"
    context = _execution_context(
        tmp_path,
        local_root=local_root,
        sorted_root=sorted_root,
        runner=RecordingRcloneMoveRunner(),
    )
    assert execute_processed_unsorted_plans(plans, context)[0].action == "moved"
    assert not source.exists()
    assert (
        sorted_root.parent / "OFFICE/2026-01-14/mini/set/photo.JPG"
    ).read_bytes() == b"office capture"
    assert execute_processed_unsorted_plans(plans, context)[0].action == "already_reconciled"


def test_office_report_rejects_parent_traversal(tmp_path: Path) -> None:
    """Allowing OFFICE does not permit an archive destination to escape its root."""

    report = tmp_path / "report.json"
    report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "moved",
                        "source_key": "IHV_UPLOAD/_unsorted/mini/photo.JPG",
                        "destination_key": "IHV/SORTED/OFFICE/../../escape.JPG",
                    }
                ]
            }
        )
    )
    plans = load_processed_unsorted_plans(report, s3_prefix="IHV_UPLOAD")
    assert plans[0].destination_relatives == (None,)
