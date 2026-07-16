"""Tests for the backup Mac pre-upload reconcile helper."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

import pytest

import reconcile_backup_before_upload as reconcile_cli
from preupload_reconcile_actions import (
    reconcile_processed_unsorted_sources,
    reconcile_sorted_prefix_moves,
)
from preupload_reconcile_runtime import (
    relative_key_under_prefix,
    rclone_env,
)


def test_reconcile_processed_unsorted_sources_moves_to_reported_destination(
    tmp_path: Path,
) -> None:
    """Processed unsorted sources are mirrored into the reported local sorted path."""

    local_root = tmp_path / "IHV-UPLOAD"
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
                            "IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-06-25/i360/"
                            "VID_20260625_120935_00_001.insv"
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
        quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE",
        conflict_quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE/20260702T010203Z",
        s3_prefix="IHV_UPLOAD",
        dry_run=False,
        rclone_bin="rclone",
        runner=fake_runner,
    )

    destination = local_root / "_sorted_data/BLOCKS/H4/2026-06-25/i360/"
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
                        "destination_key": "IHV_UPLOAD/_sorted_data/BLOCKS/H4/capture.insv",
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
        quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE",
        conflict_quarantine_root=tmp_path / "IHV-UPLOAD-QUARANTINE/20260713T010203Z",
        s3_prefix="IHV_UPLOAD",
        dry_run=False,
        rclone_bin="rclone",
        runner=fake_runner,
    )

    destination = local_root / "_sorted_data/BLOCKS/H4/capture.insv"
    assert [row.action for row in rows] == ["moved"]
    assert destination.read_bytes() == b"video"
    assert not quarantined.exists()


def test_reconcile_processed_unsorted_sources_removes_identical_duplicate(
    tmp_path: Path,
) -> None:
    """A source duplicate is removed only after canonical local bytes match exactly."""

    local_root = tmp_path / "IHV-UPLOAD"
    source = local_root / "_unsorted/I360/capture.insv"
    destination = local_root / "_sorted_data/BLOCKS/H4/capture.insv"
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
                        "destination_key": "IHV_UPLOAD/_sorted_data/BLOCKS/H4/capture.insv",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    rows = reconcile_processed_unsorted_sources(
        copy_report,
        local_root=local_root,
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
    destination = local_root / "_sorted_data/BLOCKS/H4/capture.insv"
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
                        "destination_key": "IHV_UPLOAD/_sorted_data/BLOCKS/H4/capture.insv",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    rows = reconcile_processed_unsorted_sources(
        copy_report,
        local_root=local_root,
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
    source = local_root / "_unsorted/I360/capture.insv"
    destination = local_root / "_sorted_data/BLOCKS/H4/capture.insv"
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
                        "destination_key": "IHV_UPLOAD/_sorted_data/BLOCKS/H4/capture.insv",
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


def test_reconcile_sorted_prefix_moves_uses_rclone_moveto(tmp_path: Path) -> None:
    """Applied sorted-prefix corrections are mirrored locally with rclone moves."""

    local_root = tmp_path / "IHV-UPLOAD"
    source = local_root / "_sorted_data/BLOCKS/H2/old/DJI_0001.JPG"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"image")
    mismatch_report = tmp_path / "sorted-media-mismatch-apply-report.json"
    mismatch_report.write_text(
        json.dumps(
            {
                "syncs": [
                    {
                        "status": "synced",
                        "source_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H2/old/"
                        ),
                        "destination_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H4/new/"
                        ),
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
        local_root=local_root,
        quarantine_root=tmp_path / "quarantine/20260702T010203Z",
        bucket="ihv-cenic",
        s3_prefix="IHV_UPLOAD",
        plan_csv=tmp_path / "plan.csv",
        dry_run=False,
        rclone_bin="rclone",
        runner=fake_runner,
    )

    destination = local_root / "_sorted_data/BLOCKS/H4/new/DJI_0001.JPG"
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

    local_root = tmp_path / "IHV-UPLOAD"
    source = local_root / "_sorted_data/BLOCKS/H2/old/DJI_0001.JPG"
    destination = local_root / "_sorted_data/BLOCKS/H4/new/DJI_0001.JPG"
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
                        "source_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H2/old/"
                        ),
                        "destination_uri": (
                            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/H4/new/"
                        ),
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
        local_root=local_root,
        quarantine_root=tmp_path / "quarantine/20260702T010203Z",
        bucket="ihv-cenic",
        s3_prefix="IHV_UPLOAD",
        plan_csv=tmp_path / "plan.csv",
        dry_run=False,
        rclone_bin="rclone",
        runner=fake_runner,
    )

    quarantine = (
        tmp_path / "quarantine/20260702T010203Z/_sorted_data/BLOCKS/H2/old/DJI_0001.JPG"
    )
    assert rows[0].destination == str(quarantine)
    assert rows[0].reason == (
        "sorted prefix source quarantined because destination already exists"
    )
    assert destination.read_bytes() == b"canonical"
    assert quarantine.read_bytes() == b"old"


def test_relative_key_under_prefix_and_rclone_env_defaults() -> None:
    """Path and rclone-env helpers match the backup upload layout."""

    assert (
        relative_key_under_prefix(
            "IHV_UPLOAD/_unsorted/I360/file.insv",
            "IHV_UPLOAD",
        )
        == "_unsorted/I360/file.insv"
    )
    assert relative_key_under_prefix("OTHER/_unsorted/file.insv", "IHV_UPLOAD") is None

    env = rclone_env({"S3_ENDPOINT_URL": "https://s3.example.test"})
    assert env["RCLONE_S3_PROVIDER"] == "Ceph"
    assert env["RCLONE_S3_ENV_AUTH"] == "true"
    assert env["RCLONE_S3_ENDPOINT"] == "https://s3.example.test"
    assert env["RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS"] == "false"
    assert (
        rclone_env({"RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS": "true"})[
            "RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS"
        ]
        == "true"
    )


def test_nightly_wrapper_runs_reconcile_and_clears_delete() -> None:
    """The installed LaunchAgent wrapper reconciles before the non-deleting upload."""

    script = Path("storage/macos/run-nightly-upload.sh").read_text(encoding="utf-8")
    assert '"${reconcile_script}"' in script
    assert 'PREUPLOAD_RECONCILE_REQUIRED="${PREUPLOAD_RECONCILE_REQUIRED:-1}"' in script
    assert "export DELETE_REMOVED=0" in script
    assert script.index('"${reconcile_script}"') < script.index('exec "${upload_script}"')


def test_sorted_alignment_requirement_is_independent_of_copy_requirement(monkeypatch) -> None:
    """The normal required mode does not require an absent correction report."""

    monkeypatch.delenv("PREUPLOAD_RECONCILE_REQUIRED", raising=False)
    monkeypatch.delenv("PREUPLOAD_RECONCILE_SORTED_ALIGNMENT_REQUIRED", raising=False)

    args = reconcile_cli.parse_args(["--required"])
    alignment_args = reconcile_cli.parse_args(["--require-sorted-alignment"])

    assert args.required is True
    assert args.require_sorted_alignment is False
    assert alignment_args.require_sorted_alignment is True


def test_required_reconcile_cannot_skip_sorted_alignment(monkeypatch) -> None:
    """Required mode rejects an explicit alignment bypass."""

    monkeypatch.delenv("PREUPLOAD_RECONCILE_REQUIRED", raising=False)
    monkeypatch.delenv("PREUPLOAD_RECONCILE_SORTED_ALIGNMENT_REQUIRED", raising=False)

    with pytest.raises(SystemExit):
        reconcile_cli.parse_args(
            ["--required", "--require-sorted-alignment", "--skip-sorted-alignment"]
        )


def test_main_passes_required_mode_to_both_report_fetches(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """A required run cannot silently skip the sorted-prefix report fetch."""

    local_root = tmp_path / "IHV-UPLOAD"
    local_root.mkdir()
    work_dir = tmp_path / "work"
    fetched = {
        "copy": tmp_path / "sorting-copy-report.json",
        "mismatch": tmp_path / "sorted-media-mismatch-apply-report.json",
    }
    required_calls: list[tuple[str, bool]] = []

    def fake_fetch(uri, _destination, *, required, rclone_bin):
        del rclone_bin
        required_calls.append((uri, required))
        return fetched[uri]

    monkeypatch.setattr(reconcile_cli, "fetch_report", fake_fetch)
    monkeypatch.setattr(
        reconcile_cli,
        "reconcile_processed_unsorted_sources",
        lambda *_args, **_kwargs: [],
    )
    monkeypatch.setattr(
        reconcile_cli,
        "reconcile_sorted_prefix_moves",
        lambda *_args, **_kwargs: ([], {}),
    )

    assert (
        reconcile_cli.main(
            [
                "--local-root",
                str(local_root),
                "--work-dir",
                str(work_dir),
                "--copy-report-uri",
                "copy",
                "--sorted-mismatch-report-uri",
                "mismatch",
                "--required",
                "--require-sorted-alignment",
            ]
        )
        == 0
    )
    assert required_calls == [("copy", True), ("mismatch", True)]


def test_main_returns_report_failure_before_local_reconciliation(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """A missing required alignment report stops the run before local moves."""

    local_root = tmp_path / "IHV-UPLOAD"
    local_root.mkdir()

    def fake_fetch(uri, _destination, *, required, rclone_bin):
        del required, rclone_bin
        if uri == "mismatch":
            raise RuntimeError("required report was not fetched")
        return tmp_path / "sorting-copy-report.json"

    reconcile_calls: list[object] = []
    monkeypatch.setattr(reconcile_cli, "fetch_report", fake_fetch)
    monkeypatch.setattr(
        reconcile_cli,
        "reconcile_processed_unsorted_sources",
        lambda *_args, **_kwargs: reconcile_calls.append("copy") or [],
    )

    assert (
        reconcile_cli.main(
            [
                "--local-root",
                str(local_root),
                "--work-dir",
                str(tmp_path / "work"),
                "--copy-report-uri",
                "copy",
                "--sorted-mismatch-report-uri",
                "mismatch",
                "--required",
                "--require-sorted-alignment",
            ]
        )
        == 3
    )
    assert reconcile_calls == []
