"""Contracts for the Mac Studio job that lands new media in S3 within minutes."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

import pytest

from storage.scripts.landing import landing_ledger, media_landing
from storage.scripts.locks.local_operation_lock import hold_lock


REPO_ROOT = Path(__file__).parents[4]
UPLOAD_SCRIPT = REPO_ROOT / "storage/scripts/nightly_upload/upload_ihv_data.sh"
LATER = timedelta(minutes=10)
DESTINATION = ":s3:ihv-cenic/IHV_UPLOAD"


class RecordingCopy:
    """Stand in for rclone: record each call and copy the listed files to a local folder."""

    def __init__(self, destination: Path) -> None:
        self.destination = destination
        self.calls: list[tuple[Path, list[str], str]] = []

    def __call__(self, root: Path, paths: Sequence[str], destination: str) -> None:
        self.calls.append((root, list(paths), destination))
        for relative in paths:
            source = root / relative
            if source.exists():
                target = self.destination / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)

    @property
    def copied(self) -> list[str]:
        return sorted(path for _, paths, _ in self.calls for path in paths)


def _write(path: Path, text: str = "media") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _nightly_ok(path: Path, started: datetime) -> None:
    path.write_text(
        json.dumps(
            {"status": "ok", "stage": "complete", "run_started_at": started.isoformat()}
        ),
        encoding="utf-8",
    )


def _settings(
    tmp_path: Path, nightly_tree: Path, trees: Sequence[Path] = ()
) -> media_landing.LandingSettings:
    return media_landing.LandingSettings(
        nightly_tree=nightly_tree,
        trees=tuple(trees),
        destination=DESTINATION,
        ledger_file=tmp_path / "state/media-landing.sqlite",
        state_file=tmp_path / "state/media-landing-state.json",
        nightly_state_file=tmp_path / "state/nightly-upload-state.json",
        lock_file=tmp_path / "state/media-tree-operation.lock",
        lock_wait_seconds=0.05,
    )


def _now_after_files() -> datetime:
    """Return a clock reading after every file written so far has settled."""

    return datetime.now(timezone.utc) + LATER


def _state(settings: media_landing.LandingSettings) -> dict:
    return json.loads(settings.state_file.read_text(encoding="utf-8"))


@pytest.fixture
def external(tmp_path: Path) -> Path:
    """Return the nightly's source tree, the one that seeds the ledger."""

    root = tmp_path / "ext/IHV-UPLOAD"
    root.mkdir(parents=True)
    return root


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """Return the NVMe tree, walked on every run once the seed exists."""

    root = tmp_path / "nvme/IHV-UPLOAD"
    root.mkdir(parents=True)
    return root


@pytest.fixture
def settings(tmp_path: Path, external: Path, tree: Path) -> media_landing.LandingSettings:
    """Return settings for both trees after a nightly run that succeeded an hour ago."""

    landing = _settings(tmp_path, external, [tree])
    landing.nightly_state_file.parent.mkdir(parents=True)
    _nightly_ok(landing.nightly_state_file, datetime.now(timezone.utc) - timedelta(hours=1))
    return landing


@contextmanager
def _unreadable(folder: Path) -> Iterator[None]:
    folder.chmod(0)
    try:
        yield
    finally:
        folder.chmod(0o755)


def _shell_excludes(text: str, array: str) -> list[str]:
    block = re.search(rf"^{array}=\((.*?)^\)", text, re.S | re.M)
    assert block, array
    return re.findall(r'--exclude "([^"]+)"', block.group(1))


def test_excludes_match_the_nightly_raw_filters() -> None:
    """Land exactly the files that the nightly raw upload would copy."""

    script = UPLOAD_SCRIPT.read_text(encoding="utf-8")
    expected = _shell_excludes(script, "common_filters") + _shell_excludes(
        script, "raw_filters"
    )
    assert media_landing.RAW_EXCLUDES == tuple(expected)


@pytest.mark.parametrize(
    "relative",
    [
        ".DS_Store",
        "a/b/.DS_Store",
        "a/._x.MP4",
        "a/.x.MP4.~1a2b",
        ".sync_06fe0200594e.db",
        "a/.sync_06fe0200594e.db-wal",
        "M3M/x.MP4-chunking-2453901686-4-0",
        "_watch/run.json",
        "a/_coordination/media-inventory.lock",
        "_dagster_artifacts/r/s.json",
    ],
)
def test_excluded_paths_follow_rclone_rules_at_every_depth(relative: str) -> None:
    """Skip what the nightly raw filters skip, at any folder depth."""

    assert media_landing.is_excluded(relative)


@pytest.mark.parametrize(
    "relative",
    [
        "M3M/x.MP4",
        "M3M/x.SRT",
        "a/_watchlist/x.MP4",
        "a/watch/x.MP4",
        "_watch",
        "a/x.DS_Store",
    ],
)
def test_media_paths_are_not_excluded(relative: str) -> None:
    """Keep media and names that only resemble an excluded pattern."""

    assert not media_landing.is_excluded(relative)


def test_partition_seeds_waits_and_lands_by_change_time() -> None:
    """Seed files the nightly owns, hold files still changing, and land the rest."""

    now_ns = 10_000_000_000_000
    settle_ns = 300 * 10**9
    cutoff_ns = now_ns - 3_600 * 10**9

    def file(name: str, ctime_ns: int) -> landing_ledger.LocalFile:
        return landing_ledger.LocalFile(name, 1, 1, ctime_ns)

    old = file("old.MP4", cutoff_ns - 1)
    settled = file("settled.MP4", now_ns - settle_ns)
    fresh = file("fresh.MP4", now_ns - settle_ns + 1)

    seed, ready, waiting = media_landing.partition_unlanded(
        [old, settled, fresh], now_ns=now_ns, settle_ns=settle_ns, seed_cutoff_ns=cutoff_ns
    )
    assert (seed, ready, waiting) == ([old], [settled], [fresh])

    seed, ready, waiting = media_landing.partition_unlanded(
        [old, settled, fresh], now_ns=now_ns, settle_ns=settle_ns, seed_cutoff_ns=None
    )
    assert (seed, ready, waiting) == ([], [old, settled], [fresh])


def test_first_run_seeds_nightly_files_and_lands_newer_ones(
    tmp_path: Path, external: Path
) -> None:
    """Record files the nightly copied, and land files that arrived after it started."""

    _write(external / "M3M/old.MP4")
    time.sleep(0.01)
    cutoff = datetime.now(timezone.utc)
    time.sleep(0.01)
    _write(external / "M3M/new.MP4")
    _write(external / "M3M/.DS_Store")
    settings = _settings(tmp_path, external)
    settings.nightly_state_file.parent.mkdir(parents=True)
    _nightly_ok(settings.nightly_state_file, cutoff)
    copy = RecordingCopy(tmp_path / "s3")

    state = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)

    assert copy.calls == [(external, ["M3M/new.MP4"], DESTINATION)]
    assert state["status"] == "ok"
    assert state["landed_files"] == 1
    assert state["seeded_files"] == 1
    assert state["last_success_at"] == state["run_started_at"]
    assert list(state["trees_walked_at"]) == [str(external)]
    assert _state(settings) == state


def test_nvme_tree_never_seeds_and_skips_versions_the_ledger_has(
    tmp_path: Path, external: Path, tree: Path
) -> None:
    """Land an NVMe-only file with an old change time, and skip its tree's synced copies."""

    _write(external / "M3M/synced.MP4")
    shutil.copy2(external / "M3M/synced.MP4", _write(tree / "M3M/synced.MP4"))
    _write(tree / "M3M/nvme-only.MP4")
    settings = _settings(tmp_path, external, [tree])
    settings.nightly_state_file.parent.mkdir(parents=True)
    _nightly_ok(settings.nightly_state_file, datetime.now(timezone.utc) + timedelta(seconds=1))
    copy = RecordingCopy(tmp_path / "s3")

    state = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)

    assert copy.calls == [(tree, ["M3M/nvme-only.MP4"], DESTINATION)]
    assert (state["status"], state["seeded_files"], state["landed_files"]) == ("ok", 1, 1)
    assert sorted(state["trees_walked_at"]) == sorted([str(external), str(tree)])


def test_other_trees_wait_for_the_nightly_tree_seed(
    settings: media_landing.LandingSettings, tmp_path: Path, tree: Path
) -> None:
    """Copy nothing until a successful nightly lets the external tree seed the ledger."""

    _nightly_ok(settings.nightly_state_file, datetime.now(timezone.utc))
    nightly = json.loads(settings.nightly_state_file.read_text(encoding="utf-8"))
    settings.nightly_state_file.write_text(
        json.dumps({**nightly, "status": "failing"}), encoding="utf-8"
    )
    _write(tree / "M3M/new.MP4")
    copy = RecordingCopy(tmp_path / "s3")

    state = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)

    assert state["status"] == "failing"
    assert "nightly" in state["reason"]
    assert "wait for the first walk" in state["reason"]
    assert copy.calls == []
    assert state["trees_walked_at"] == {}

    _nightly_ok(settings.nightly_state_file, datetime.now(timezone.utc))
    state = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    assert state["status"] == "ok"
    assert copy.copied == ["M3M/new.MP4"]


def test_unreadable_folder_stops_the_seed(
    settings: media_landing.LandingSettings, tmp_path: Path, external: Path, tree: Path
) -> None:
    """Record no seed when a folder of the nightly tree cannot be read."""

    _write(external / "M3M/old.MP4")
    _write(external / "locked/old.MP4")
    _write(tree / "M3M/new.MP4")
    copy = RecordingCopy(tmp_path / "s3")

    with _unreadable(external / "locked"):
        state = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)

    assert state["status"] == "failing"
    assert "seed walk stopped" in state["reason"]
    assert str(external / "locked") in state["reason"]
    assert (state["seeded_files"], copy.calls) == (0, [])

    state = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    assert (state["status"], state["seeded_files"]) == ("ok", 0)
    assert copy.copied == ["M3M/new.MP4", "M3M/old.MP4", "locked/old.MP4"]


def test_unreadable_folder_fails_the_run_while_other_files_land(
    settings: media_landing.LandingSettings, tmp_path: Path, tree: Path
) -> None:
    """Report a folder that a later walk cannot read, and land the files it could read."""

    copy = RecordingCopy(tmp_path / "s3")
    media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    _write(tree / "M3M/new.MP4")
    _write(tree / "locked/later.MP4")

    with _unreadable(tree / "locked"):
        state = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)

    assert state["status"] == "failing"
    assert str(tree / "locked") in state["reason"]
    assert copy.copied == ["M3M/new.MP4"]

    media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    assert copy.copied == ["M3M/new.MP4", "locked/later.MP4"]


def test_file_still_changing_waits_for_a_later_run(
    settings: media_landing.LandingSettings, tmp_path: Path, tree: Path
) -> None:
    """Hold a file whose change time is recent, then land it once it settles."""

    _write(tree / "M3M/new.MP4")
    copy = RecordingCopy(tmp_path / "s3")

    state = media_landing.run_landing(settings, now=datetime.now(timezone.utc), copy=copy)
    assert copy.calls == []
    assert state["pending_files"] == 1

    media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    assert copy.copied == ["M3M/new.MP4"]


def test_each_version_lands_once_and_moved_in_folders_land(
    settings: media_landing.LandingSettings, tmp_path: Path, tree: Path
) -> None:
    """The ledger finds new paths even when their files keep old change times."""

    staging = _write(tmp_path / "nvme/staging/DJI_001/a.MP4").parent
    _write(tree / "M3M/new.MP4")
    copy = RecordingCopy(tmp_path / "s3")
    media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    assert copy.copied == ["M3M/new.MP4"]

    os.rename(staging, tree / "M3M/DJI_001")
    _write(tree / "M3M/new.MP4", "edited media")
    media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    assert copy.calls[-1][1] == ["M3M/DJI_001/a.MP4", "M3M/new.MP4"]


def test_file_gone_before_the_copy_is_not_recorded(
    settings: media_landing.LandingSettings, tmp_path: Path, tree: Path
) -> None:
    """Leave a file that moved away during the copy out of the ledger."""

    source = _write(tree / "M3M/new.MP4")
    copy = RecordingCopy(tmp_path / "s3")

    def vanish_then_copy(root: Path, paths: Sequence[str], destination: str) -> None:
        source.rename(tmp_path / "moved-away.MP4")
        copy(root, paths, destination)

    state = media_landing.run_landing(settings, now=_now_after_files(), copy=vanish_then_copy)
    assert state["landed_files"] == 0

    (tmp_path / "moved-away.MP4").rename(source)
    media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    assert copy.calls[-1][1] == ["M3M/new.MP4"]


def test_busy_lock_skips_the_run_and_keeps_the_last_success(
    settings: media_landing.LandingSettings, tmp_path: Path, tree: Path
) -> None:
    """Skip while another operation holds the lock, name it, and keep the last success."""

    copy = RecordingCopy(tmp_path / "s3")
    first = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    _write(tree / "M3M/new.MP4")

    with hold_lock(settings.lock_file, operation="nightly-upload", wait_seconds=1):
        state = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)

    assert state["status"] == "skipped"
    assert "nightly-upload" in state["reason"]
    assert state["last_success_at"] == first["last_success_at"]
    assert state["trees_walked_at"] == first["trees_walked_at"]
    assert copy.calls == []


def test_copy_runs_after_the_lock_is_released(
    settings: media_landing.LandingSettings, tmp_path: Path, tree: Path
) -> None:
    """Let bisync and the nightly take the lock while a long upload runs."""

    _write(tree / "M3M/new.MP4")
    copy = RecordingCopy(tmp_path / "s3")

    def copy_while_taking_the_lock(root: Path, paths: Sequence[str], destination: str) -> None:
        with hold_lock(settings.lock_file, operation="upload-bisync", wait_seconds=0.05):
            copy(root, paths, destination)

    state = media_landing.run_landing(
        settings, now=_now_after_files(), copy=copy_while_taking_the_lock
    )

    assert state["status"] == "ok"
    assert copy.copied == ["M3M/new.MP4"]


def test_missing_tree_fails_the_run_while_other_trees_land(
    tmp_path: Path, external: Path, tree: Path
) -> None:
    """Fail on an unmounted volume, and still land the trees that are present."""

    unmounted = Path("/Volumes/ihv-landing-test-not-mounted/IHV-UPLOAD")
    settings = _settings(tmp_path, external, [unmounted, tree])
    settings.nightly_state_file.parent.mkdir(parents=True)
    _nightly_ok(settings.nightly_state_file, datetime.now(timezone.utc) - timedelta(hours=1))
    _write(tree / "M3M/new.MP4")
    copy = RecordingCopy(tmp_path / "s3")

    state = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)

    assert state["status"] == "failing"
    assert "ihv-landing-test-not-mounted" in state["reason"]
    assert state["last_success_at"] == ""
    assert copy.copied == ["M3M/new.MP4"]


def test_ledger_error_still_writes_a_failing_state(
    settings: media_landing.LandingSettings, tmp_path: Path
) -> None:
    """Publish a failing state when the ledger cannot open, so the watchdog sees it."""

    copy = RecordingCopy(tmp_path / "s3")
    first = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    broken = replace(settings, ledger_file=tmp_path / "state")

    state = media_landing.run_landing(broken, now=_now_after_files(), copy=copy)

    assert state["status"] == "failing"
    assert "landing stopped" in state["reason"]
    assert state["last_success_at"] == first["last_success_at"]
    assert state["trees_walked_at"] == first["trees_walked_at"]
    assert _state(settings) == state


def test_nightly_tree_walks_once_per_interval(
    settings: media_landing.LandingSettings, tmp_path: Path, external: Path
) -> None:
    """Walk the external tree again only when its last walk is an hour old."""

    copy = RecordingCopy(tmp_path / "s3")
    now = _now_after_files()
    media_landing.run_landing(settings, now=now, copy=copy)
    _write(external / "M3M/ext-only.MP4")
    later = _now_after_files()

    media_landing.run_landing(settings, now=later, copy=copy)
    assert copy.calls == []

    state = media_landing.run_landing(settings, now=now + timedelta(minutes=61), copy=copy)
    assert copy.calls == [(external, ["M3M/ext-only.MP4"], DESTINATION)]
    walked = datetime.fromisoformat(state["trees_walked_at"][str(external)])
    assert walked == now + timedelta(minutes=61)


def test_copy_failure_fails_the_run_and_retries_later(
    settings: media_landing.LandingSettings, tmp_path: Path, tree: Path
) -> None:
    """Fail the run when rclone fails, and land the same files on the next run."""

    _write(tree / "M3M/new.MP4")

    def broken(root: Path, paths: Sequence[str], destination: str) -> None:
        raise subprocess.CalledProcessError(7, ["rclone", "copy"])

    state = media_landing.run_landing(settings, now=_now_after_files(), copy=broken)
    assert state["status"] == "failing"
    assert "rclone" in state["reason"]

    copy = RecordingCopy(tmp_path / "s3")
    state = media_landing.run_landing(settings, now=_now_after_files(), copy=copy)
    assert state["status"] == "ok"
    assert copy.copied == ["M3M/new.MP4"]


def test_real_rclone_copies_the_selected_files(
    tmp_path: Path, tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Copy only the listed files, including names with spaces, with the real rclone."""

    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is required for the local landing integration test")
    _write(tree / "M3M/DJI 001/a b.MP4")
    _write(tree / "M3M/not-selected.MP4")
    destination = tmp_path / "s3/IHV_UPLOAD"
    monkeypatch.setenv("RCLONE_CONFIG", os.devnull)

    media_landing.rclone_copy(rclone)(tree, ["M3M/DJI 001/a b.MP4"], str(destination))

    copied = sorted(p.relative_to(destination).as_posix() for p in destination.rglob("*.MP4"))
    assert copied == ["M3M/DJI 001/a b.MP4"]
