"""The archive parity job copies only missing captures, and never replaces a file."""

from __future__ import annotations

from collections.abc import Iterator
import json
import os
from pathlib import Path
import shutil
import unicodedata

import pytest

from storage.scripts.archive_parity import archive_parity
from storage.scripts.removals import removal_ledger


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """Give a local bucket and an archive with each kind of S3-only object."""

    if shutil.which("rclone") is None:
        pytest.skip("rclone is required for the parity listing and copy")
    monkeypatch.setenv("RCLONE_CONFIG", os.devnull)
    bucket = tmp_path / "bucket"
    archive = tmp_path / "archive"
    upload, sorted_tree = archive / "IHV-UPLOAD", archive / "IHV/SORTED"
    for key, text in {
        "IHV_UPLOAD/a/clip.mp4": "lost capture",
        "IHV_UPLOAD/a/clip.SRT": "lost sidecar",
        "IHV_UPLOAD/_reference/notes.pdf": "not a capture",
        "IHV_UPLOAD/_dagster_artifacts/run.json": "S3 only by design",
        "IHV_UPLOAD/b/sorted-in-flight.mp4": "sorted in S3 first",
        "IHV_UPLOAD/c/removed-duplicate.jpg": "removed on purpose",
        "IHV_UPLOAD/d/part.mp4-chunking-1-2-0": "temporary piece",
        "IHV/SORTED/x/kept.jpg": "on both",
        "IHV/SORTED/x/differs.jpg": "S3 version",
    }.items():
        _write(bucket / key, text)
    upload.mkdir(parents=True)
    _write(sorted_tree / "x/kept.jpg", "on both")
    _write(sorted_tree / "x/differs.jpg", "the archive version")
    _write(sorted_tree / "elsewhere/sorted-in-flight.mp4", "sorted in S3 first")
    removal_ledger.append(
        tmp_path / "ledger.jsonl",
        removal_ledger.Removal(
            path=str(upload / "c/removed-duplicate.jpg"),
            size=18,
            sha256="0" * 64,
            kept=str(sorted_tree / "x/kept.jpg"),
            s3_key="IHV_UPLOAD/c/removed-duplicate.jpg",
            plan_sha256="1" * 64,
            removed_at="2026-12-25T00:00:00+00:00",
        ),
    )
    return {"tmp": tmp_path, "bucket": bucket, "upload": upload, "sorted": sorted_tree}


def _main(layout: dict[str, Path], *extra: str) -> tuple[int, dict[str, object]]:
    tmp = layout["tmp"]
    code = archive_parity.main(
        [
            "--remote",
            str(layout["bucket"]),
            "--pair",
            f"IHV_UPLOAD={layout['upload']}",
            "--pair",
            f"IHV/SORTED={layout['sorted']}",
            "--elsewhere",
            str(layout["upload"]),
            "--elsewhere",
            str(layout["sorted"]),
            "--stage",
            str(tmp / "archive/.ihv-archive-parity"),
            "--logs",
            str(tmp / "logs"),
            "--ledger",
            str(tmp / "ledger.jsonl"),
            "--state-file",
            str(tmp / "state.json"),
            "--lock-file",
            str(tmp / "lock"),
            "--reports-root",
            str(tmp / "reports"),
            "--archive-volume",
            "/",
            *extra,
        ]
    )
    return code, json.loads((tmp / "state.json").read_text())


def test_copies_each_missing_capture_and_reports_the_rest(
    layout: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the lost capture and its sidecar come back; every other kind stays reported."""

    monkeypatch.setattr(archive_parity, "FREE_SPACE_MARGIN", 0)
    code, state = _main(layout)

    assert code == 1, state
    assert (layout["upload"] / "a/clip.mp4").read_text() == "lost capture"
    assert (layout["upload"] / "a/clip.SRT").read_text() == "lost sidecar"
    assert (layout["sorted"] / "x/differs.jpg").read_text() == "the archive version"
    for absent in (
        "_reference/notes.pdf",
        "b/sorted-in-flight.mp4",
        "c/removed-duplicate.jpg",
    ):
        assert not (layout["upload"] / absent).exists()
    assert state["copied_count"] == 2
    assert state["missing_others_listed"] == ["IHV_UPLOAD/_reference/notes.pdf"]
    assert state["size_differs_listed"] == ["IHV/SORTED/x/differs.jpg"]
    assert state["ledger_skipped"] == 1
    assert state["error"] == ""
    assert not (layout["tmp"] / "archive/.ihv-archive-parity").exists() or not any(
        (layout["tmp"] / "archive/.ihv-archive-parity").rglob("*.mp4")
    )

    again, state = _main(layout)
    assert again == 0, state
    assert state["missing_captures"] == 0


def test_limits_and_dry_runs_copy_nothing(
    layout: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dry run only reports, and a run over its file limit stops before any copy."""

    monkeypatch.setattr(archive_parity, "FREE_SPACE_MARGIN", 0)
    code, state = _main(layout, "--dry-run")
    assert code == 0
    assert state["missing_captures"] == 2
    assert not (layout["upload"] / "a/clip.mp4").exists()

    code, state = _main(layout, "--max-files", "1")
    assert code == 2
    assert "exceed the limits" in str(state["error"])
    assert not (layout["upload"] / "a/clip.mp4").exists()
    assert not (layout["tmp"] / "archive/.ihv-archive-parity").exists()


def test_a_file_that_appears_before_placement_is_never_replaced(
    layout: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A capture placed by another job after staging keeps its bytes."""

    monkeypatch.setattr(archive_parity, "FREE_SPACE_MARGIN", 0)
    real_stage = archive_parity.stage

    def stage_then_land(*args: object, **kwargs: object) -> list[archive_parity.Missing]:
        staged = real_stage(*args, **kwargs)  # type: ignore[arg-type]
        _write(layout["upload"] / "a/clip.mp4", "landed meanwhile")
        return staged

    monkeypatch.setattr(archive_parity, "stage", stage_then_land)
    code, state = _main(layout)

    assert (layout["upload"] / "a/clip.mp4").read_text() == "landed meanwhile"
    assert state["copied_count"] == 1
    assert state["staged_unplaced"] == 1
    assert code == 1


def test_an_unmounted_archive_stops_before_any_listing(layout: dict[str, Path]) -> None:
    """A plain folder in place of the drive stops the job before any listing or copy."""

    code, state = _main(layout, "--archive-volume", str(layout["tmp"]))

    assert code == 2
    assert "is not a mounted volume" in str(state["error"])
    assert "s3_objects" not in state
    assert not (layout["upload"] / "a/clip.mp4").exists()


def test_an_unreadable_folder_stops_before_any_copy(
    layout: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A folder that the job cannot read stops it, so its files never look missing."""

    real_walk = os.walk

    def walk_with_a_denied_folder(
        top: str, **kwargs: object
    ) -> Iterator[tuple[str, list[str], list[str]]]:
        onerror = kwargs["onerror"]
        assert callable(onerror)
        onerror(PermissionError(13, "Operation not permitted", str(Path(top) / "denied")))
        yield from real_walk(top)

    monkeypatch.setattr(archive_parity.os, "walk", walk_with_a_denied_folder)
    code, state = _main(layout)

    assert code == 2
    assert "cannot read" in str(state["error"]) and "denied" in str(state["error"])
    assert "missing_captures" not in state
    assert not (layout["upload"] / "a/clip.mp4").exists()


def test_a_missing_tree_stops_before_any_copy(layout: dict[str, Path]) -> None:
    """A pair tree that is not there stops the job, so its S3 objects never look missing."""

    shutil.rmtree(layout["sorted"])
    code, state = _main(layout)

    assert code == 2
    assert f"{layout['sorted']} is not a folder" in str(state["error"])
    assert not (layout["upload"] / "a/clip.mp4").exists()


def test_without_a_new_reconcile_the_drive_is_listed_once(
    layout: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no reconcile report after the listing, the job places under the lock at once."""

    monkeypatch.setattr(archive_parity, "FREE_SPACE_MARGIN", 0)
    _write(layout["tmp"] / "reports/20261224T100010Z/preupload-reconcile-report.json", "{}")
    calls = []
    real_survey = archive_parity.survey

    def counted_survey(*args: object, **kwargs: object) -> object:
        calls.append(1)
        return real_survey(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(archive_parity, "survey", counted_survey)
    code, state = _main(layout)

    assert code == 1, state
    assert len(calls) == 1
    assert "listed_again" not in state
    assert state["copied_count"] == 2


def test_a_reconcile_during_the_copy_makes_the_job_list_again(
    layout: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A capture that a reconcile sorted meanwhile is found by name and size, not placed."""

    monkeypatch.setattr(archive_parity, "FREE_SPACE_MARGIN", 0)
    real_stage = archive_parity.stage

    def stage_while_a_reconcile_sorts(
        *args: object, **kwargs: object
    ) -> list[archive_parity.Missing]:
        staged = real_stage(*args, **kwargs)  # type: ignore[arg-type]
        _write(layout["sorted"] / "y/clip.mp4", "lost capture")
        report = layout["tmp"] / "reports/29991231T235959Z/preupload-reconcile-report.json"
        _write(report, "{}")
        return staged

    monkeypatch.setattr(archive_parity, "stage", stage_while_a_reconcile_sorts)
    code, state = _main(layout)

    assert state["listed_again"] is True
    assert not (layout["upload"] / "a/clip.mp4").exists()
    assert (layout["upload"] / "a/clip.SRT").read_text() == "lost sidecar"
    assert state["copied_count"] == 1
    assert state["staged_unplaced"] == 1
    assert code == 1


def test_a_key_in_nfd_is_copied_by_its_exact_name(
    layout: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A key that a Mac uploaded in NFD is asked for and placed by its exact S3 name."""

    monkeypatch.setattr(archive_parity, "FREE_SPACE_MARGIN", 0)
    key = unicodedata.normalize("NFD", "e/Flörl.jpg")
    _write(layout["bucket"] / "IHV_UPLOAD" / key, "nfd capture")

    code, state = _main(layout)

    assert code == 1, state
    assert state["copied_count"] == 3
    assert (layout["upload"] / key).read_text() == "nfd capture"
    listing = next((layout["tmp"] / "logs").rglob("IHV_UPLOAD.list"))
    assert key in listing.read_text(encoding="utf-8").splitlines()
