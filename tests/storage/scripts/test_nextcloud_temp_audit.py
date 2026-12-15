"""Nextcloud temporary-file exclusion and independent audit coverage."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path

import pytest

from sensors.chirpstack.local_archive.nextcloud_temp_audit import (
    audit_nextcloud_temp_files,
)
from ingestion.intake.unsorted_intake_sets import is_intake_object
from storage.scripts.nextcloud_temp_files import (
    is_nextcloud_temporary_file,
    nextcloud_temporary_file_parts,
)


def test_nextcloud_chunk_names_are_exact_and_excluded_from_intake() -> None:
    """Match only exact Nextcloud chunk names, and keep them out of intake."""

    path = "M3M/set/video.MP4-chunking-2453901686-4-2"

    assert is_nextcloud_temporary_file(path)
    assert nextcloud_temporary_file_parts(path) == {
        "original_name": "video.MP4",
        "transfer_id": "2453901686",
        "chunk_count": 4,
        "chunk_index": 2,
    }
    assert not is_intake_object({"Key": f"IHV_UPLOAD/_unsorted/{path}"})
    assert is_intake_object({"Key": "IHV_UPLOAD/_unsorted/M3M/set/video.MP4"})
    assert not is_nextcloud_temporary_file("video.MP4-chunking-not-a-transfer")
    assert not is_nextcloud_temporary_file("video.MP4-chunking-123-0-0")
    assert not is_nextcloud_temporary_file("video.MP4-chunking-123-2-2")


def test_audit_separates_active_chunks_and_orphans_with_counterpart_evidence(
    tmp_path: Path,
) -> None:
    """Separate active chunks from aged orphans, and record whether a counterpart exists."""

    now = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)
    root = tmp_path / "_unsorted"
    group = root / "M3M" / "set"
    group.mkdir(parents=True)
    old_with_complete = group / "complete.MP4-chunking-100-2-0"
    old_missing = group / "missing.MP4-chunking-200-3-1"
    active = group / "active.MP4-chunking-300-2-0"
    counterpart = group / "complete.MP4"
    for path, size in (
        (old_with_complete, 11),
        (old_missing, 13),
        (active, 17),
        (counterpart, 23),
    ):
        path.write_bytes(b"x" * size)
    old_epoch = (now - timedelta(days=2)).timestamp()
    active_epoch = (now - timedelta(hours=1)).timestamp()
    os.utime(old_with_complete, (old_epoch, old_epoch))
    os.utime(old_missing, (old_epoch, old_epoch))
    os.utime(active, (active_epoch, active_epoch))

    first = audit_nextcloud_temp_files([root], now=now, orphan_age_seconds=86_400)
    result = audit_nextcloud_temp_files(
        [root],
        now=now + timedelta(hours=6, seconds=1),
        orphan_age_seconds=86_400,
        confirmation_seconds=21_600,
        previous_payload=first.to_payload(),
    )

    assert result.temporary_file_count == 3
    assert first.orphan_file_count == 0
    assert first.aged_candidate_file_count == 2
    assert first.unconfirmed_aged_file_count == 2
    assert result.orphan_file_count == 2
    assert result.orphan_group_count == 2
    assert result.active_file_count == 1
    assert result.orphan_bytes == 24
    assert result.complete_counterpart_group_count == 1
    assert result.missing_counterpart_group_count == 1
    assert result.unconfirmed_aged_file_count == 0
    assert {item["original_relative_path"] for item in result.orphan_samples} == {
        "M3M/set/complete.MP4",
        "M3M/set/missing.MP4",
    }


def test_audit_raises_when_a_folder_cannot_be_listed(tmp_path: Path) -> None:
    """An unreadable folder is an audit failure, not an empty folder."""

    blocked = tmp_path / "M3M"
    blocked.mkdir()
    (blocked / "video.MP4-chunking-123-2-0").write_bytes(b"chunk")
    blocked.chmod(0)
    try:
        with pytest.raises(PermissionError):
            audit_nextcloud_temp_files([tmp_path], now=datetime.now(timezone.utc))
    finally:
        blocked.chmod(0o755)


def test_audit_skips_a_folder_that_disappears_during_the_walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A folder that a concurrent move removes is gone, not unreadable."""

    real_walk = os.walk

    def walk_with_vanished_folder(root, onerror=None):
        if onerror is not None:
            onerror(FileNotFoundError(2, "No such file or directory", str(tmp_path / "gone")))
        yield from real_walk(root, onerror=onerror)

    monkeypatch.setattr(
        "sensors.chirpstack.local_archive.nextcloud_temp_audit.os.walk",
        walk_with_vanished_folder,
    )

    audit = audit_nextcloud_temp_files([tmp_path], now=datetime.now(timezone.utc))

    assert audit.to_payload()["temporary_file_count"] == 0


def _aged_chunk(path: Path, now: datetime) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"chunk")
    old_epoch = (now - timedelta(days=2)).timestamp()
    os.utime(path, (old_epoch, old_epoch))
    return path


def test_audit_finds_chunks_in_every_tree_and_keeps_trees_apart(tmp_path: Path) -> None:
    """Scan each synced tree, and count the same transfer in two trees as two groups."""

    now = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
    nvme, external, sorted_tree = (tmp_path / name for name in ("nvme", "ext", "ihv"))
    sorted_tree.mkdir()
    for root in (nvme, external):
        _aged_chunk(root / "_unsorted/M3M/set/video.MP4-chunking-100-2-0", now)

    audit = audit_nextcloud_temp_files([nvme, external, sorted_tree], now=now)

    assert audit.roots == (str(nvme), str(external), str(sorted_tree))
    assert audit.aged_candidate_group_count == 2
    assert [
        (item["root"], item["relative_path"]) for item in audit.candidate_observations
    ] == [
        (str(external), "_unsorted/M3M/set/video.MP4-chunking-100-2-0"),
        (str(nvme), "_unsorted/M3M/set/video.MP4-chunking-100-2-0"),
    ]


def test_one_root_payload_keeps_its_stability_clock(tmp_path: Path) -> None:
    """Match a version 2 record by absolute path, so a confirmed orphan stays confirmed."""

    now = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
    tree = tmp_path / "ext/IHV-UPLOAD"
    chunk = _aged_chunk(tree / "_unsorted/M3M/set/video.MP4-chunking-100-2-0", now)
    stat = chunk.stat()
    earlier = (now - timedelta(hours=7)).isoformat()
    version_2 = {
        "version": 2,
        "root": str(tree / "_unsorted"),
        "candidate_observations": [
            {
                "relative_path": "M3M/set/video.MP4-chunking-100-2-0",
                "size": stat.st_size,
                "modified_at_ns": stat.st_mtime_ns,
                "stable_since": earlier,
            }
        ],
    }

    audit = audit_nextcloud_temp_files(
        [tree], now=now, confirmation_seconds=21_600, previous_payload=version_2
    )

    assert audit.orphan_file_count == 1
    assert audit.orphan_samples[0]["stable_since"] == earlier


def test_missing_tree_fails_the_audit(tmp_path: Path) -> None:
    """Fail when one synced tree is unavailable, naming that tree."""

    present = tmp_path / "nvme"
    present.mkdir()
    missing = tmp_path / "ext/IHV"

    with pytest.raises(FileNotFoundError, match="ext/IHV"):
        audit_nextcloud_temp_files([present, missing], now=datetime.now(timezone.utc))
