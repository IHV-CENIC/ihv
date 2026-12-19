"""Contracts for the watchdog checks of the Trash and hold folders."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from storage.scripts.mac_watchdog import media_folder_checks
from tests.support.mac_watchdog_test_support import watchdog_config


NOW = datetime(2026, 12, 15, 3, tzinfo=timezone.utc)


def _touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    return path


def test_missing_or_empty_trash_passes(tmp_path: Path) -> None:
    """Pass when the Trash folder does not exist or holds only non-media files."""

    config = watchdog_config(tmp_path)
    assert media_folder_checks.media_trash_check(config).ok

    _touch(config.media_trash_roots[0] / "notes.txt")
    _touch(config.media_trash_roots[0] / ".DS_Store")
    result = media_folder_checks.media_trash_check(config)

    assert (result.name, result.ok) == ("media-trash", True)


def test_media_in_a_trash_fails_until_it_leaves(tmp_path: Path) -> None:
    """Fail while a capture sits in a Trash, naming it, at any depth and any case."""

    config = watchdog_config(tmp_path)
    video = _touch(config.media_trash_roots[0] / "M3M/DJI_0001_D.MP4")

    failing = media_folder_checks.media_trash_check(config)
    video.unlink()
    passing = media_folder_checks.media_trash_check(config)

    assert not failing.ok
    assert failing.details["media_files"] == [str(video)]
    assert passing.ok


def test_unreadable_trash_fails(tmp_path: Path) -> None:
    """Fail when the watchdog cannot list a Trash, because media could be there."""

    config = watchdog_config(tmp_path)
    trash = config.media_trash_roots[0]
    trash.mkdir()
    trash.chmod(0)
    try:
        result = media_folder_checks.media_trash_check(config)
    finally:
        trash.chmod(0o755)

    assert not result.ok
    assert "cannot list a Trash folder" in result.summary


def test_new_held_files_fail_once_for_the_alert_window(tmp_path: Path) -> None:
    """Fail for six hours after a file first appears in a hold, then pass while it stays."""

    config = watchdog_config(tmp_path)
    hold = config.media_hold_roots[0]
    hold.mkdir()
    assert media_folder_checks.media_hold_check(config, now=NOW).ok

    held = _touch(hold / "bisync/20261215T030000/path1/M3M/DJI_0001_D.MP4")
    first = media_folder_checks.media_hold_check(config, now=NOW)
    still = media_folder_checks.media_hold_check(config, now=NOW + timedelta(hours=5))
    later = media_folder_checks.media_hold_check(config, now=NOW + timedelta(hours=6))

    assert not first.ok
    assert first.details["new_files"] == [str(held)]
    assert not still.ok
    assert later.ok
    assert later.summary == "no new held files; 1 held in total"


def test_a_second_batch_alerts_again(tmp_path: Path) -> None:
    """Fail again when another file arrives after the first batch's window ended."""

    config = watchdog_config(tmp_path)
    hold = config.media_hold_roots[0]
    _touch(hold / "reconcile/a/one.MP4")
    media_folder_checks.media_hold_check(config, now=NOW)

    second = _touch(hold / "reconcile/b/two.MP4")
    result = media_folder_checks.media_hold_check(config, now=NOW + timedelta(hours=7))

    assert not result.ok
    assert result.details["new_files"] == [str(second)]
    assert result.details["held_count"] == 2


def test_missing_hold_folder_fails(tmp_path: Path) -> None:
    """Fail when a hold folder is missing, because its volume may be unmounted."""

    result = media_folder_checks.media_hold_check(watchdog_config(tmp_path), now=NOW)

    assert not result.ok
    assert "cannot list a hold folder" in result.summary


def test_a_failed_listing_keeps_the_first_seen_record(tmp_path: Path) -> None:
    """Keep held files out of a new batch after one run could not list their hold folder."""

    config = watchdog_config(tmp_path)
    hold = config.media_hold_roots[0]
    held = _touch(hold / "chunks/20261215T070137Z/M3M/DJI_0001_D.MP4-chunking-1-2-0")
    media_folder_checks.media_hold_check(config, now=NOW)
    hold.chmod(0)
    try:
        blocked = media_folder_checks.media_hold_check(config, now=NOW + timedelta(days=4))
    finally:
        hold.chmod(0o755)
    # On December 19 one listing failed, and the next run reported 12 held files as new.
    listed = media_folder_checks.media_hold_check(
        config, now=NOW + timedelta(days=4, minutes=1)
    )

    assert "cannot list a hold folder" in blocked.summary
    assert listed.ok, listed.summary
    assert listed.details["held_count"] == 1
    assert str(held) not in listed.details["new_files"]


def test_an_interrupted_listing_is_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pass when the first listing of a hold folder stops with an interrupted system call."""

    config = watchdog_config(tmp_path)
    hold = config.media_hold_roots[0]
    _touch(hold / "bisync/a/one.MP4")
    media_folder_checks.media_hold_check(config, now=NOW)
    walk = media_folder_checks.os.walk
    calls: list[Path] = []

    def interrupted_once(top: Path, **kwargs: object) -> object:
        calls.append(top)
        if len(calls) == 1:
            raise InterruptedError(4, "Interrupted system call")
        return walk(top, **kwargs)

    monkeypatch.setattr(media_folder_checks.os, "walk", interrupted_once)
    result = media_folder_checks.media_hold_check(config, now=NOW + timedelta(hours=7))

    assert result.ok, result.summary
    assert len(calls) == 2
