"""Regression coverage for pre-upload processed-unsorted reconciliation."""

from __future__ import annotations

import dataclasses
import errno
import json
import os
from pathlib import Path

import pytest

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


HOLD_RUN = "IHV-UPLOAD-HOLD/reconcile/20260713T010203Z"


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
        hold_root=tmp_path / HOLD_RUN,
        dry_run=False,
        rclone_bin="rclone",
        runner=runner,
    )


def _refuse_unlink(path: Path, missing_ok: bool = False) -> None:
    """Fail the test when reconciliation deletes a local file."""

    del missing_ok
    raise AssertionError(f"reconcile deleted {path}")


def _duplicate_fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create one local source whose canonical sorted copy has the same bytes."""

    local_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    source = local_root / "_unsorted/I360/capture.insv"
    destination = sorted_root / "H4/capture.insv"
    source.parent.mkdir(parents=True)
    destination.parent.mkdir(parents=True)
    source.write_bytes(b"same")
    destination.write_bytes(b"same")
    return local_root, sorted_root, source


def _duplicate_plan() -> tuple[ProcessedUnsortedSourcePlan]:
    """Return the processed-source plan used by the duplicate fixtures."""

    return (
        ProcessedUnsortedSourcePlan(
            source_relative=Path("_unsorted/I360/capture.insv"),
            destination_relatives=(Path("H4/capture.insv"),),
        ),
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


def test_execute_processed_unsorted_plans_holds_identical_duplicate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A verified duplicate moves to the run's holding folder and is never deleted."""

    local_root, sorted_root, source = _duplicate_fixture(tmp_path)
    os.utime(source, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
    monkeypatch.setattr(Path, "unlink", _refuse_unlink)

    rows = execute_processed_unsorted_plans(
        _duplicate_plan(),
        _execution_context(
            tmp_path,
            local_root=local_root,
            sorted_root=sorted_root,
            runner=lambda _command: None,
        ),
    )

    held = tmp_path / HOLD_RUN / "_unsorted/I360/capture.insv"
    assert [row.action for row in rows] == ["duplicate_held"]
    assert rows[0].to_dict()["hold_path"] == str(held)
    assert not source.exists()
    assert held.read_bytes() == b"same"
    assert held.stat().st_mtime_ns == 1_700_000_000_000_000_000
    assert (sorted_root / "H4/capture.insv").read_bytes() == b"same"


def test_execute_processed_unsorted_plans_holds_historical_quarantine_duplicates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Identical quarantine copies keep their quarantine path inside the holding folder."""

    local_root, sorted_root, source = _duplicate_fixture(tmp_path)
    quarantined = tmp_path / "IHV-UPLOAD-QUARANTINE/20260702T010203Z/_unsorted/I360"
    quarantined /= "capture.insv"
    quarantined.parent.mkdir(parents=True)
    quarantined.write_bytes(b"same")
    monkeypatch.setattr(Path, "unlink", _refuse_unlink)

    rows = execute_processed_unsorted_plans(
        _duplicate_plan(),
        _execution_context(
            tmp_path,
            local_root=local_root,
            sorted_root=sorted_root,
            runner=lambda _command: None,
        ),
    )

    hold = tmp_path / HOLD_RUN
    held_quarantine = hold / "IHV-UPLOAD-QUARANTINE/20260702T010203Z/_unsorted/I360"
    held_quarantine /= "capture.insv"
    assert [row.action for row in rows] == ["duplicate_held", "duplicate_held"]
    assert [row.hold_path for row in rows] == [
        str(hold / "_unsorted/I360/capture.insv"),
        str(held_quarantine),
    ]
    assert not source.exists()
    assert not quarantined.exists()
    assert held_quarantine.read_bytes() == b"same"


def test_execute_processed_unsorted_plans_dry_run_reports_hold_without_changes(
    tmp_path: Path,
) -> None:
    """A dry run names the holding path but leaves every local file in place."""

    local_root, sorted_root, source = _duplicate_fixture(tmp_path)
    context = _execution_context(
        tmp_path,
        local_root=local_root,
        sorted_root=sorted_root,
        runner=lambda _command: None,
    )

    rows = execute_processed_unsorted_plans(
        _duplicate_plan(), dataclasses.replace(context, dry_run=True)
    )

    assert [row.action for row in rows] == ["dry_run_duplicate"]
    assert rows[0].hold_path == str(tmp_path / HOLD_RUN / "_unsorted/I360/capture.insv")
    assert source.read_bytes() == b"same"
    assert not (tmp_path / "IHV-UPLOAD-HOLD").exists()


def test_execute_processed_unsorted_plans_keeps_source_when_hold_path_exists(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An occupied holding path fails the row and overwrites nothing."""

    local_root, sorted_root, source = _duplicate_fixture(tmp_path)
    held = tmp_path / HOLD_RUN / "_unsorted/I360/capture.insv"
    held.parent.mkdir(parents=True)
    held.write_bytes(b"earlier hold")
    monkeypatch.setattr(Path, "unlink", _refuse_unlink)

    rows = execute_processed_unsorted_plans(
        _duplicate_plan(),
        _execution_context(
            tmp_path,
            local_root=local_root,
            sorted_root=sorted_root,
            runner=lambda _command: None,
        ),
    )

    assert [row.action for row in rows] == ["hold_failed"]
    assert "already exists" in rows[0].reason
    assert source.read_bytes() == b"same"
    assert held.read_bytes() == b"earlier hold"


def test_execute_processed_unsorted_plans_keeps_source_when_rename_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed same-volume rename reports the error and never falls back to a delete."""

    local_root, sorted_root, source = _duplicate_fixture(tmp_path)

    def cross_device_rename(self: Path, target: Path) -> Path:
        """Fail like a rename across two volumes."""

        raise OSError(errno.EXDEV, os.strerror(errno.EXDEV), str(self), str(target))

    monkeypatch.setattr(Path, "rename", cross_device_rename)
    monkeypatch.setattr(Path, "unlink", _refuse_unlink)

    rows = execute_processed_unsorted_plans(
        _duplicate_plan(),
        _execution_context(
            tmp_path,
            local_root=local_root,
            sorted_root=sorted_root,
            runner=lambda _command: None,
        ),
    )

    assert [row.action for row in rows] == ["hold_failed"]
    assert os.strerror(errno.EXDEV) in rows[0].reason
    assert source.read_bytes() == b"same"
    assert not (tmp_path / HOLD_RUN / "_unsorted/I360/capture.insv").exists()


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


def _historical_conflict_fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create one earlier quarantine copy whose canonical sorted copy has other bytes."""

    local_root = tmp_path / "IHV-UPLOAD"
    sorted_root = tmp_path / "IHV/SORTED/BLOCKS"
    quarantined = tmp_path / "IHV-UPLOAD-QUARANTINE/20260712T010203Z/_unsorted/I360"
    quarantined /= "capture.insv"
    destination = sorted_root / "H4/capture.insv"
    quarantined.parent.mkdir(parents=True)
    destination.parent.mkdir(parents=True)
    quarantined.write_bytes(b"new")
    destination.write_bytes(b"existing")
    return local_root, sorted_root, quarantined


@pytest.mark.parametrize(
    "destination_relatives",
    [(Path("H4/capture.insv"),), (None,)],
    ids=["canonical-destination-differs", "no-safe-destination"],
)
def test_historical_quarantine_conflict_stays_in_its_quarantine_folder(
    tmp_path: Path,
    destination_relatives: tuple[Path | None, ...],
) -> None:
    """A quarantined copy stays put, so each night does not move it to a new quarantine."""

    local_root, sorted_root, quarantined = _historical_conflict_fixture(tmp_path)
    runner = RecordingRcloneMoveRunner()
    plans = (
        ProcessedUnsortedSourcePlan(
            source_relative=Path("_unsorted/I360/capture.insv"),
            destination_relatives=destination_relatives,
        ),
    )
    context = _execution_context(
        tmp_path, local_root=local_root, sorted_root=sorted_root, runner=runner
    )
    next_night = dataclasses.replace(
        context,
        conflict_quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE/20260714T010203Z",
    )

    first = execute_processed_unsorted_plans(plans, context)
    second = execute_processed_unsorted_plans(plans, next_night)

    assert [row.action for row in first + second] == ["kept_in_quarantine"] * 2
    assert all(row.source == str(quarantined) for row in first + second)
    assert runner.calls == []
    assert quarantined.read_bytes() == b"new"
    assert (sorted_root / "H4/capture.insv").read_bytes() == b"existing"


def test_current_source_conflict_moves_while_its_quarantined_copy_stays(
    tmp_path: Path,
) -> None:
    """Only the copy below the upload root moves into this run's quarantine folder."""

    local_root, sorted_root, quarantined = _historical_conflict_fixture(tmp_path)
    source = local_root / "_unsorted/I360/capture.insv"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"newer")
    plans = (
        ProcessedUnsortedSourcePlan(
            source_relative=Path("_unsorted/I360/capture.insv"),
            destination_relatives=(Path("H4/capture.insv"), None),
        ),
    )

    rows = execute_processed_unsorted_plans(
        plans,
        _execution_context(
            tmp_path,
            local_root=local_root,
            sorted_root=sorted_root,
            runner=RecordingRcloneMoveRunner(),
        ),
    )

    current = tmp_path / "IHV-UPLOAD-QUARANTINE/20260713T010203Z/_unsorted/I360"
    assert [row.action for row in rows] == ["moved", "kept_in_quarantine"]
    assert (current / "capture.insv").read_bytes() == b"newer"
    assert quarantined.read_bytes() == b"new"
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
