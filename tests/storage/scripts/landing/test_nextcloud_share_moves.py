"""Contracts for finding the files that the Mac moved from one Nextcloud share to another."""

from __future__ import annotations

import os
from pathlib import Path

from storage.scripts.landing.nextcloud_share_moves import (
    MoveBatch,
    ShareMove,
    local_files,
    move_batches,
    plan_moves,
)


VIDEO = (42_539_340_101, 1_792_239_075)


def _write(path: Path, data: bytes, mtime: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.utime(path, (mtime, mtime))


def test_a_file_that_left_one_share_for_another_moves() -> None:
    """Pair the file that IHV gained with the file of the same name that IHV-UPLOAD lost."""

    known = {"IHV-UPLOAD": {"_unsorted/I360/VID_005.insv": VIDEO}, "IHV": {}}
    local = {"IHV-UPLOAD": {}, "IHV": {"SORTED/B-North/i360/VID_005.insv": VIDEO}}

    assert plan_moves(local, known) == [
        ShareMove(
            "IHV-UPLOAD",
            "_unsorted/I360/VID_005.insv",
            "IHV",
            "SORTED/B-North/i360/VID_005.insv",
            VIDEO[0],
        )
    ]


def test_times_one_second_apart_still_match() -> None:
    """Accept the one-second difference that Nextcloud's whole seconds can make."""

    known = {"A": {"x/v.mp4": (10, 100)}, "B": {}}
    local = {"A": {}, "B": {"y/v.mp4": (10, 101)}}

    assert len(plan_moves(local, known)) == 1


def test_a_move_needs_the_same_name_size_and_time() -> None:
    """Leave a file for the syncs when its name, size, or time differs from the lost file."""

    known = {"A": {"x/v.mp4": (10, 100)}, "B": {}}
    for gained in ({"y/w.mp4": (10, 100)}, {"y/v.mp4": (11, 100)}, {"y/v.mp4": (10, 102)}):
        assert plan_moves({"A": {}, "B": gained}, known) == []


def test_a_move_needs_one_candidate_on_each_side() -> None:
    """Move nothing when two lost files or two gained files could pair."""

    two_lost = {"A": {"x/v.mp4": (10, 100)}, "C": {"z/v.mp4": (10, 100)}, "B": {}}
    assert plan_moves({"A": {}, "C": {}, "B": {"y/v.mp4": (10, 100)}}, two_lost) == []
    one_lost = {"A": {"x/v.mp4": (10, 100)}, "B": {}, "C": {}}
    two_gained = {"A": {}, "B": {"y/v.mp4": (10, 100)}, "C": {"z/v.mp4": (10, 100)}}
    assert plan_moves(two_gained, one_lost) == []


def test_files_that_stay_in_their_share_and_empty_files_never_move() -> None:
    """Leave a move inside one share to rclone's renames, and never pair empty files."""

    known = {"A": {"x/v.mp4": (10, 100), "x/empty": (0, 100)}, "B": {}}
    local = {"A": {"y/v.mp4": (10, 100)}, "B": {"y/empty": (0, 100)}}

    assert plan_moves(local, known) == []


def test_a_file_that_the_source_share_still_has_does_not_move() -> None:
    """Treat a copy as no move: the source share still has the file on the Mac."""

    known = {"A": {"x/v.mp4": (10, 100)}, "B": {}}
    local = {"A": {"x/v.mp4": (10, 100)}, "B": {"y/v.mp4": (10, 100)}}

    assert plan_moves(local, known) == []


def test_local_files_take_the_first_tree_and_skip_excluded_names_and_links(
    tmp_path: Path,
) -> None:
    """List a union of trees as the sync reads it, without links or bookkeeping files."""

    first, second = tmp_path / "nvme", tmp_path / "ext"
    _write(first / "a/v.mp4", b"12345", 100)
    _write(second / "a/v.mp4", b"1234567", 200)
    _write(second / "b/w.mp4", b"12", 300)
    _write(second / "b/.DS_Store", b"x", 300)
    (second / "b/link.mp4").symlink_to(second / "b/w.mp4")

    files = local_files((first, second), lambda name: name == ".DS_Store")

    assert files == {"a/v.mp4": (5, 100), "b/w.mp4": (2, 300)}


def test_moves_group_by_source_and_target_folder() -> None:
    """Run one server move for each pair of folders, with the file names that move."""

    moves = [
        ShareMove("IHV-UPLOAD", "_unsorted/I360/b.lrv", "IHV", "SORTED/B/b.lrv", 1),
        ShareMove("IHV-UPLOAD", "_unsorted/I360/a.insv", "IHV", "SORTED/B/a.insv", 1),
        ShareMove("IHV-UPLOAD", "_unsorted/I360/c.insv", "IHV", "SORTED/C/c.insv", 1),
        ShareMove("IHV", "top.mp4", "IHV-UPLOAD", "top.mp4", 1),
    ]

    assert move_batches(moves) == [
        MoveBatch("IHV", "IHV-UPLOAD", ("top.mp4",)),
        MoveBatch("IHV-UPLOAD/_unsorted/I360", "IHV/SORTED/B", ("a.insv", "b.lrv")),
        MoveBatch("IHV-UPLOAD/_unsorted/I360", "IHV/SORTED/C", ("c.insv",)),
    ]
