"""Contracts for the one-way push from the Mac Studio trees to the Nextcloud shares."""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import closing
from datetime import datetime, timedelta, timezone
import gzip
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess

import pytest

from storage.scripts.landing import landing_ledger, nextcloud_push
from storage.scripts.landing.landing_ledger import LocalFile


NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
REMOTE = "nextcloud:"


class FakeRclone:
    """Stand in for rclone: record each command and write the report that a test supplies."""

    def __init__(self) -> None:
        self.commands: list[list[str]] = []
        self.reports: dict[str, list[str]] = {}
        self.fail_sync: set[str] = set()
        self.fail_copy = False
        self.listings: list[tuple[str, list[str]]] = []
        self.log_lines = [
            "2026/12/15 12:03:00 DEBUG : pacer: low level retry 1/10 (error 504)",
            "2026/12/15 12:03:09 ERROR : big.mp4: Failed to copy: 403 Forbidden",
        ]
        self.held: dict[str, list[dict[str, object]]] = {}
        self.fail_list = False
        self.moves: list[tuple[str, str, list[str]]] = []
        self.fail_move = False
        self.on_sync: list[object] = []

    def __call__(self, command: Sequence[str]) -> None:
        self.commands.append(list(command))
        if "--log-file" in command:
            log = Path(command[command.index("--log-file") + 1])
            log.write_text("".join(f"{line}\n" for line in self.log_lines))
        if command[1] == "copy":
            listing = Path(command[command.index("--files-from-raw") + 1])
            self.listings.append((command[2], listing.read_text().split()))
            if self.fail_copy:
                raise subprocess.CalledProcessError(1, list(command))
        if command[1] == "move":
            listing = Path(command[command.index("--files-from-raw") + 1])
            self.moves.append((command[2], command[3], listing.read_text().split()))
            if self.fail_move:
                raise subprocess.CalledProcessError(1, list(command))
        if command[1] != "sync":
            return
        for hook in self.on_sync:
            hook(command)  # type: ignore[operator]
        share = command[3].removeprefix(REMOTE)
        report = Path(command[command.index("--combined") + 1])
        report.write_text("".join(f"{line}\n" for line in self.reports.get(share, [])))
        if share in self.fail_sync:
            raise subprocess.CalledProcessError(7, list(command))

    def lsjson(self, command: Sequence[str]) -> str:
        """Record one listing and return the held files that a test supplies for its folder."""

        self.commands.append(list(command))
        if self.fail_list:
            raise subprocess.CalledProcessError(3, list(command))
        return json.dumps(self.held.get(command[2], []))

    def of(self, verb: str) -> list[list[str]]:
        return [command for command in self.commands if command[1] == verb]


def _settings(tmp_path: Path, **changes: object) -> nextcloud_push.PushSettings:
    upload = tmp_path / "nvme/IHV-UPLOAD"
    external = tmp_path / "ext/IHV-UPLOAD"
    sorted_tree = tmp_path / "ext/IHV"
    for tree in (upload, external, sorted_tree):
        tree.mkdir(parents=True, exist_ok=True)
    settings = nextcloud_push.PushSettings(
        shares=(
            nextcloud_push.Share("IHV-UPLOAD", (upload, external)),
            nextcloud_push.Share("IHV", (sorted_tree,)),
        ),
        remote=REMOTE,
        landing_ledger=tmp_path / "state/media-landing.sqlite",
        database=tmp_path / "state/nextcloud-push.sqlite",
        state_file=tmp_path / "state/nextcloud-push-state.json",
        rclone_log_dir=tmp_path / "logs/nextcloud-push-rclone",
    )
    return nextcloud_push.PushSettings(**{**settings.__dict__, **changes})


def _push(
    settings: nextcloud_push.PushSettings,
    rclone: FakeRclone,
    *,
    now: datetime = NOW,
    client: bool = False,
    **kwargs: object,
) -> dict[str, object]:
    return nextcloud_push.run_push(
        settings,
        now=now,
        run=rclone,
        list_json=rclone.lsjson,
        client_running=lambda: client,
        **kwargs,
    )


def _write(path: Path, data: bytes, mtime: int) -> None:
    """Write one local file with a set modification time."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.utime(path, (mtime, mtime))


def _held(path: str, size: int, mtime: int) -> dict[str, object]:
    """Return one ``rclone lsjson`` entry for a held server version."""

    moment = datetime.fromtimestamp(mtime, timezone.utc)
    return {
        "Path": path,
        "Name": Path(path).name,
        "Size": size,
        "ModTime": moment.strftime("%Y-%m-%dT%H:%M:%S.000000000Z"),
        "IsDir": False,
    }


def _land(ledger: Path, root: Path, paths: Sequence[str], at_ns: int) -> None:
    with landing_ledger.open_ledger(ledger) as connection:
        landing_ledger.record_landed(
            connection, root, [LocalFile(path, 5, 1, 1) for path in paths], at_ns=at_ns
        )
        connection.commit()


def test_union_source_reads_both_upload_trees_read_only() -> None:
    """List both IHV-UPLOAD trees as one source, and read a shared path from the first."""

    assert nextcloud_push.source_path([Path("/a/IHV")]) == "/a/IHV"
    assert (
        nextcloud_push.source_path([Path("/n/IHV-UPLOAD"), Path("/e/IHV-UPLOAD")])
        == ":union,upstreams='/n/IHV-UPLOAD:ro /e/IHV-UPLOAD:ro',search_policy=ff:"
    )


def test_sync_holds_removed_files_in_a_dated_folder_outside_the_share(tmp_path: Path) -> None:
    """Sync each share with a dated holding folder, a move cap, and the bisync excludes."""

    rclone = FakeRclone()
    state = _push(_settings(tmp_path, max_moves=25), rclone)

    assert state["status"] == "ok"
    upload, sorted_share = rclone.of("sync")
    assert upload[2].startswith(":union,")
    assert upload[3] == "nextcloud:IHV-UPLOAD"
    assert sorted_share[2:4] == [str(tmp_path / "ext/IHV"), "nextcloud:IHV"]
    flags = dict(zip(upload[4::2], upload[5::2], strict=False))
    assert flags["--backup-dir"] == "nextcloud:IHV-PUSH-HOLD/IHV-UPLOAD/20261215T120000Z"
    assert flags["--max-delete"] == "25"
    assert "*-chunking-*-*-*" in upload
    assert "--dry-run" not in upload


def test_sync_renames_moved_files_on_the_server(tmp_path: Path) -> None:
    """Ask rclone to rename a server file that the Mac moved, matched by name and time."""

    rclone = FakeRclone()
    _push(_settings(tmp_path), rclone)

    for sync in rclone.of("sync"):
        assert "--track-renames" in sync
        assert sync[sync.index("--track-renames-strategy") + 1] == "modtime,leaf"


def test_a_moved_file_counts_as_renamed_not_held_or_uploaded(tmp_path: Path) -> None:
    """A rename moves nothing into the hold folder, so it does not count toward the cap."""

    rclone = FakeRclone()
    rclone.reports["IHV"] = [
        "- old/a.tif",
        '- old/f "q".tif',
        "+ new/a.tif",
        '+ new/f "q".tif',
        "+ c.tif",
        "- gone.mov",
    ]
    rclone.log_lines = [
        '2026/12/15 12:03:00 INFO  : new/a.tif: Renamed from "old/a.tif"',
        '2026/12/15 12:03:00 INFO  : new/f "q".tif: Renamed from "old/f \\"q\\".tif"',
    ]
    state = _push(_settings(tmp_path, max_moves=1), rclone)

    record = state["shares"]["IHV"]
    assert state["status"] == "ok"
    assert record["counts"] == {
        "unchanged": 0,
        "uploaded": 1,
        "replaced": 0,
        "held": 1,
        "errors": 0,
        "renamed": 2,
    }
    assert record["server_only"] == ["gone.mov"]


def test_server_only_files_are_the_held_files_that_the_mac_never_had(tmp_path: Path) -> None:
    """Report a held path as server-only unless an earlier sync saw it on the Mac."""

    settings = _settings(tmp_path)
    rclone = FakeRclone()
    rclone.reports["IHV-UPLOAD"] = ["= a.mp4", "+ new.mp4", "* changed.mp4", "- server.mov"]
    first = _push(settings, rclone)
    rclone.reports["IHV-UPLOAD"] = ["= new.mp4", "= changed.mp4", "- a.mp4", "- other.mov"]
    second = _push(settings, rclone, now=NOW + timedelta(days=1))

    upload = first["shares"]["IHV-UPLOAD"]
    assert upload["counts"] == {
        "unchanged": 1,
        "uploaded": 1,
        "replaced": 1,
        "held": 1,
        "errors": 0,
        "renamed": 0,
    }
    assert upload["server_only"] == ["server.mov"]
    later = second["shares"]["IHV-UPLOAD"]
    assert later["server_only"] == ["other.mov"]
    assert later["counts"]["held"] == 2
    assert later["last_sync_at"] == (NOW + timedelta(days=1)).isoformat()


def test_a_failed_sync_retries_after_an_hour_then_waits_twice_as_long(tmp_path: Path) -> None:
    """Retry a failed share soon, double each wait, and merge server-only files meanwhile."""

    settings = _settings(tmp_path)
    rclone = FakeRclone()
    rclone.reports["IHV-UPLOAD"] = ["= a.mp4"]
    _push(settings, rclone)
    rclone.reports["IHV-UPLOAD"] = ["- stray.mov"]
    rclone.fail_sync.add("IHV-UPLOAD")
    failed = _push(settings, rclone, now=NOW + timedelta(days=1))
    early = _push(settings, rclone, now=NOW + timedelta(days=1, minutes=59))
    failed_again = _push(settings, rclone, now=NOW + timedelta(days=1, hours=1))
    rclone.fail_sync.clear()
    waiting = _push(settings, rclone, now=NOW + timedelta(days=1, hours=2, minutes=59))
    rclone.reports["IHV-UPLOAD"] = ["- a.mp4", "- other.mov"]
    retried = _push(settings, rclone, now=NOW + timedelta(days=1, hours=3))

    assert "IHV-UPLOAD: rclone sync failed" in failed["reason"]
    assert failed["shares"]["IHV-UPLOAD"]["failed_attempts"] == 1
    assert early["status"] == waiting["status"] == "failing"
    assert failed_again["shares"]["IHV-UPLOAD"]["failed_attempts"] == 2
    assert [command[3] for command in rclone.of("sync")].count("nextcloud:IHV-UPLOAD") == 4
    upload = retried["shares"]["IHV-UPLOAD"]
    assert retried["status"] == "ok"
    assert "failed_attempts" not in upload
    assert upload["server_only"] == ["stray.mov", "other.mov"]
    assert upload["server_only_count"] == 2
    assert upload["last_sync_at"] == (NOW + timedelta(days=1, hours=3)).isoformat()


def test_retry_waits_never_pass_the_sync_interval(tmp_path: Path) -> None:
    """Cap the doubled wait at the daily interval, so a share still syncs once a day."""

    settings = _settings(tmp_path, retry_interval_seconds=3600 * 16)
    rclone = FakeRclone()
    rclone.fail_sync.add("IHV")
    _push(settings, rclone)
    _push(settings, rclone, now=NOW + timedelta(hours=16))
    _push(settings, rclone, now=NOW + timedelta(hours=16 + 23, minutes=29))
    _push(settings, rclone, now=NOW + timedelta(hours=16 + 23, minutes=30))

    assert [command[3] for command in rclone.of("sync")].count("nextcloud:IHV") == 3


def test_a_failed_sync_keeps_its_debug_log_and_names_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Keep rclone's low-level retries of a failed sync, which its normal output leaves out."""

    settings = _settings(tmp_path)
    rclone = FakeRclone()
    rclone.fail_sync.add("IHV-UPLOAD")

    state = _push(settings, rclone)

    kept = settings.rclone_log_dir / "sync-IHV-UPLOAD-20261215T120000Z.log.gz"
    assert all(
        command[command.index("--log-level") + 1] == "DEBUG" for command in rclone.of("sync")
    )
    assert [path.name for path in settings.rclone_log_dir.iterdir()] == [kept.name]
    assert "low level retry 1/10" in gzip.decompress(kept.read_bytes()).decode()
    assert f"rclone log kept at {kept}" in state["shares"]["IHV-UPLOAD"]["error"]
    printed = capsys.readouterr().err
    assert "403 Forbidden" in printed
    assert "low level retry" not in printed


def test_a_failed_landing_push_keeps_its_debug_log(tmp_path: Path) -> None:
    """Keep the log of a failed landing copy, which sends the largest new files."""

    settings = _settings(tmp_path)
    upload = settings.shares[0].sources[0]
    _land(settings.landing_ledger, upload, ["old.mp4"], 1)
    rclone = FakeRclone()
    _push(settings, rclone)
    _land(settings.landing_ledger, upload, ["new.mp4"], 2)
    rclone.fail_copy = True

    state = _push(settings, rclone, now=NOW + timedelta(minutes=10))

    kept = settings.rclone_log_dir / "push-IHV-UPLOAD-20261215T121000Z.log.gz"
    assert kept.is_file()
    assert f"rclone log kept at {kept}" in state["reason"]


def test_a_log_that_cannot_be_kept_still_reports_the_failure(tmp_path: Path) -> None:
    """Report the rclone failure and sync the next share when the log folder is unusable."""

    blocker = tmp_path / "logs-file"
    blocker.write_text("not a folder")
    settings = _settings(tmp_path, rclone_log_dir=blocker / "nextcloud-push-rclone")
    rclone = FakeRclone()
    rclone.fail_sync.add("IHV-UPLOAD")

    state = _push(settings, rclone)

    assert "rclone log not kept" in state["shares"]["IHV-UPLOAD"]["error"]
    assert state["shares"]["IHV"]["last_sync_at"] == NOW.isoformat()


def test_many_failures_in_a_row_keep_the_daily_wait(tmp_path: Path) -> None:
    """Keep the wait at the sync interval however long a share keeps failing."""

    settings = _settings(tmp_path)
    record = {"failed_attempts": 5000, "last_attempt_at": NOW.isoformat()}

    assert not nextcloud_push._sync_due(settings, record, NOW + timedelta(hours=23))
    assert nextcloud_push._sync_due(settings, record, NOW + timedelta(hours=23.5))


def test_only_the_newest_rclone_logs_stay(tmp_path: Path) -> None:
    """Drop the oldest kept logs, so a share that keeps failing cannot fill the disk."""

    settings = _settings(tmp_path, kept_rclone_logs=2)
    rclone = FakeRclone()
    rclone.fail_sync.add("IHV")
    for hours in (0, 1, 3):
        _push(settings, rclone, now=NOW + timedelta(hours=hours))

    assert sorted(path.name for path in settings.rclone_log_dir.iterdir()) == [
        "sync-IHV-20261215T130000Z.log.gz",
        "sync-IHV-20261215T150000Z.log.gz",
    ]


def test_a_replaced_server_version_that_the_mac_never_had_is_listed(tmp_path: Path) -> None:
    """Name each replaced file whose held server version is not the Mac's last version."""

    settings = _settings(tmp_path)
    tree = settings.shares[1].sources[0]
    _write(tree / "a.mp4", b"first", 1_700_000_000)
    _write(tree / "b.mp4", b"first", 1_700_000_000)
    rclone = FakeRclone()
    rclone.reports["IHV"] = ["= a.mp4", "= b.mp4"]
    _push(settings, rclone)
    _write(tree / "a.mp4", b"second", 1_700_100_000)
    _write(tree / "b.mp4", b"second", 1_700_100_000)
    rclone.reports["IHV"] = ["* a.mp4", "* b.mp4"]
    hold = "nextcloud:IHV-PUSH-HOLD/IHV/20261216T120000Z"
    rclone.held[hold] = [_held("a.mp4", 5, 1_700_000_000), _held("b.mp4", 9, 1_700_050_000)]

    replaced = _push(settings, rclone, now=NOW + timedelta(days=1))
    rclone.reports["IHV"] = ["= a.mp4", "= b.mp4"]
    next_sync = _push(settings, rclone, now=NOW + timedelta(days=2))

    share = replaced["shares"]["IHV"]
    assert share["server_replaced"] == ["b.mp4"]
    assert share["server_replaced_count"] == 1
    assert share["server_replaced_hold"] == "IHV-PUSH-HOLD/IHV/"
    assert [command[2] for command in rclone.of("lsjson")] == [hold]
    assert next_sync["shares"]["IHV"]["server_replaced_count"] == 0


def test_the_landing_push_records_the_version_it_sent(tmp_path: Path) -> None:
    """Treat a held server version as the Mac's when the landing push sent it."""

    settings = _settings(tmp_path)
    upload = settings.shares[0].sources[0]
    _land(settings.landing_ledger, upload, ["old.mp4"], 1)
    rclone = FakeRclone()
    _push(settings, rclone)
    _land(settings.landing_ledger, upload, ["new.mp4"], 2)
    _push(settings, rclone, now=NOW + timedelta(minutes=10))
    rclone.reports["IHV-UPLOAD"] = ["* new.mp4"]
    hold = "nextcloud:IHV-PUSH-HOLD/IHV-UPLOAD/20261216T120000Z"
    rclone.held[hold] = [_held("new.mp4", 5, 0)]

    state = _push(settings, rclone, now=NOW + timedelta(days=1))

    assert state["shares"]["IHV-UPLOAD"]["server_replaced_count"] == 0


def test_a_replaced_file_counts_when_its_held_version_cannot_be_read(tmp_path: Path) -> None:
    """Count every replaced file when the listing fails, so no unchecked version passes."""

    settings = _settings(tmp_path)
    rclone = FakeRclone()
    rclone.reports["IHV"] = ["* a.mp4"]
    rclone.fail_list = True

    state = _push(settings, rclone)

    share = state["shares"]["IHV"]
    assert share["server_replaced"] == ["a.mp4"]
    assert "returned non-zero exit status 3" in share["server_replaced_check_error"]
    assert state["status"] == "ok"


def test_an_older_database_gains_version_columns(tmp_path: Path) -> None:
    """Add version columns to an older known table, and count each unknown version."""

    settings = _settings(tmp_path)
    settings.database.parent.mkdir(parents=True)
    with closing(sqlite3.connect(settings.database)) as database:
        database.execute(
            "CREATE TABLE known (share TEXT NOT NULL, path TEXT NOT NULL, "
            "PRIMARY KEY (share, path)) WITHOUT ROWID"
        )
        database.execute("INSERT INTO known VALUES ('IHV', 'a.mp4')")
        database.commit()
    rclone = FakeRclone()
    rclone.reports["IHV"] = ["* a.mp4"]
    rclone.held["nextcloud:IHV-PUSH-HOLD/IHV/20261215T120000Z"] = [_held("a.mp4", 5, 0)]

    state = _push(settings, rclone)

    assert state["shares"]["IHV"]["server_replaced"] == ["a.mp4"]


def test_a_dry_run_lists_no_held_versions(tmp_path: Path) -> None:
    """Skip the version check in a dry run, because a dry run holds nothing."""

    rclone = FakeRclone()
    rclone.reports["IHV"] = ["* a.mp4"]

    _push(_settings(tmp_path, dry_run=True), rclone)

    assert rclone.of("lsjson") == []


def test_a_sync_that_reaches_the_move_cap_waits_for_a_forced_run(tmp_path: Path) -> None:
    """Block a share whose sync held the cap, so a lost tree cannot empty it day by day."""

    settings = _settings(tmp_path, max_moves=2)
    rclone = FakeRclone()
    rclone.reports["IHV"] = ["- a.mov", "- b.mov"]
    rclone.fail_sync.add("IHV")
    capped = _push(settings, rclone)
    rclone.fail_sync.clear()
    later = _push(settings, rclone, now=NOW + timedelta(days=3))
    forced = _push(settings, rclone, now=NOW + timedelta(days=3, hours=1), force_sync=True)

    assert capped["shares"]["IHV"]["blocked"] is True
    assert "the move cap, so it waits for us" in capped["reason"]
    assert later["status"] == "failing"
    assert [command[3] for command in rclone.of("sync")].count("nextcloud:IHV") == 2
    assert forced["status"] == "ok"
    assert "blocked" not in forced["shares"]["IHV"]


def test_the_push_refuses_to_run_while_the_nextcloud_client_runs(tmp_path: Path) -> None:
    """Change nothing on the server while the two-way client could follow a held file."""

    rclone = FakeRclone()
    state = _push(_settings(tmp_path), rclone, client=True)

    assert state["status"] == "failing"
    assert "Nextcloud client is running" in state["reason"]
    assert rclone.commands == []


def test_a_dry_run_reports_without_state_and_ignores_the_client(tmp_path: Path) -> None:
    """Pass --dry-run, keep the reports, skip the landing push, and write no state."""

    settings = _settings(tmp_path, dry_run=True)
    _land(settings.landing_ledger, tmp_path / "nvme/IHV-UPLOAD", ["x.mp4"], 1)
    rclone = FakeRclone()
    rclone.reports["IHV"] = ["- lost.mov"]
    state = _push(settings, rclone, client=True, report_dir=tmp_path / "review")

    assert state["status"] == "ok"
    assert rclone.of("copy") == []
    assert all("--dry-run" in command for command in rclone.of("sync"))
    assert state["shares"]["IHV"]["server_only"] == ["lost.mov"]
    assert "last_sync_at" not in state["shares"]["IHV"]
    assert not settings.state_file.exists()
    assert not settings.database.exists()
    assert (tmp_path / "review/IHV-20261215T120000Z.combined").read_text() == "- lost.mov\n"


def test_a_missing_or_unmounted_tree_stops_its_share_before_rclone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Never sync a share from an absent tree, which rclone would read as empty."""

    settings = _settings(tmp_path)
    (tmp_path / "ext/IHV").rmdir()
    rclone = FakeRclone()
    state = _push(settings, rclone)

    assert state["status"] == "failing"
    assert "IHV: source tree missing or not mounted" in state["reason"]
    assert [command[3] for command in rclone.of("sync")] == ["nextcloud:IHV-UPLOAD"]
    (tmp_path / "ext/IHV-UPLOAD").rmdir()
    later = _push(settings, rclone, now=NOW + timedelta(days=1))
    assert "IHV-UPLOAD: source tree missing or not mounted" in later["reason"]
    assert len(rclone.of("sync")) == 1
    monkeypatch.setattr(nextcloud_push.os.path, "ismount", lambda path: False)
    monkeypatch.setattr(Path, "is_dir", lambda self: True)
    assert not nextcloud_push._tree_ready(Path("/Volumes/ihv-studio-ext/IHV"))


def test_each_share_syncs_once_a_day_unless_forced(tmp_path: Path) -> None:
    """Skip a share whose last sync is newer than the interval, unless the run forces it."""

    settings = _settings(tmp_path)
    rclone = FakeRclone()
    _push(settings, rclone)
    _push(settings, rclone, now=NOW + timedelta(hours=1))
    assert len(rclone.of("sync")) == 2
    _push(settings, rclone, now=NOW + timedelta(hours=2), force_sync=True)
    _push(settings, rclone, now=NOW + timedelta(hours=24))
    assert len(rclone.of("sync")) == 4
    _push(settings, rclone, now=NOW + timedelta(hours=26))
    assert len(rclone.of("sync")) == 6


def test_landed_files_go_to_the_upload_share_once_with_holding(tmp_path: Path) -> None:
    """Copy each landed version from its tree, hold what it replaces, and send it once."""

    settings = _settings(tmp_path)
    nvme = tmp_path / "nvme/IHV-UPLOAD"
    external = tmp_path / "ext/IHV-UPLOAD"
    rclone = FakeRclone()
    _push(settings, rclone)
    _land(settings.landing_ledger, nvme, ["M3M/a.MP4", "M3M/a.SRT"], 100)
    _land(settings.landing_ledger, external, ["I360/b.insv"], 100)
    state = _push(settings, rclone, now=NOW + timedelta(minutes=10))
    _push(settings, rclone, now=NOW + timedelta(minutes=20))

    assert sorted(rclone.listings) == [
        (str(external), ["I360/b.insv"]),
        (str(nvme), ["M3M/a.MP4", "M3M/a.SRT"]),
    ]
    copy = rclone.of("copy")[0]
    assert copy[3] == "nextcloud:IHV-UPLOAD"
    assert copy[copy.index("--backup-dir") + 1] == (
        "nextcloud:IHV-PUSH-HOLD/IHV-UPLOAD/20261215T121000Z"
    )
    assert state["pushed_files"] == 3


def test_the_first_landing_push_only_marks_what_landed_before_it(tmp_path: Path) -> None:
    """Leave earlier landed versions to the share's first sync, and send later ones."""

    settings = _settings(tmp_path)
    nvme = tmp_path / "nvme/IHV-UPLOAD"
    _land(settings.landing_ledger, nvme, ["old.MP4"], 100)
    rclone = FakeRclone()
    first = _push(settings, rclone)
    _land(settings.landing_ledger, nvme, ["new.MP4"], 200)
    second = _push(settings, rclone, now=NOW + timedelta(minutes=10))

    assert first["pushed_files"] == 0
    assert second["pushed_files"] == 1
    assert rclone.listings == [(str(nvme), ["new.MP4"])]


def test_a_tree_committed_after_the_push_read_its_run_still_lands(tmp_path: Path) -> None:
    """Push a version recorded at the push mark after the push read the ledger."""

    settings = _settings(tmp_path)
    rclone = FakeRclone()
    _push(settings, rclone)
    _land(settings.landing_ledger, tmp_path / "nvme/IHV-UPLOAD", ["first.MP4"], 100)
    _push(settings, rclone, now=NOW + timedelta(minutes=10))
    _land(settings.landing_ledger, tmp_path / "ext/IHV-UPLOAD", ["late.MP4"], 100)
    state = _push(settings, rclone, now=NOW + timedelta(minutes=20))

    assert state["pushed_files"] == 1
    assert rclone.listings[-1] == (str(tmp_path / "ext/IHV-UPLOAD"), ["late.MP4"])


def test_a_failed_or_unmounted_landing_push_retries_on_the_next_run(tmp_path: Path) -> None:
    """Keep the push mark when a copy fails or its tree is gone, so a later run sends it."""

    settings = _settings(tmp_path)
    nvme = tmp_path / "nvme/IHV-UPLOAD"
    rclone = FakeRclone()
    _push(settings, rclone)
    _land(settings.landing_ledger, nvme, ["a.MP4"], 100)
    rclone.fail_copy = True
    failed = _push(settings, rclone, now=NOW + timedelta(minutes=10))
    rclone.fail_copy = False
    nvme.rename(tmp_path / "nvme-away")
    unmounted = _push(settings, rclone, now=NOW + timedelta(minutes=20))
    (tmp_path / "nvme-away").rename(nvme)
    retried = _push(settings, rclone, now=NOW + timedelta(minutes=30))

    assert "push to nextcloud:IHV-UPLOAD failed" in failed["reason"]
    assert "tree missing or not mounted, so its landed files wait" in unmounted["reason"]
    assert len(rclone.of("copy")) == 2
    assert retried["status"] == "ok"
    assert retried["pushed_files"] == 1


def test_the_state_file_is_private_json_for_the_watchdog(tmp_path: Path) -> None:
    """Write the run state where the watchdog reads it, readable only by our user."""

    settings = _settings(tmp_path)
    _push(settings, FakeRclone())

    state = json.loads(settings.state_file.read_text(encoding="utf-8"))
    assert state["status"] == "ok"
    assert set(state["shares"]) == {"IHV-UPLOAD", "IHV"}
    assert settings.state_file.stat().st_mode & 0o777 == 0o600


def test_the_command_line_takes_each_share_with_its_trees() -> None:
    """Parse repeated --share options into shares, and reject a share without a tree."""

    args = nextcloud_push.parse_args(
        ["--remote", REMOTE, "--share", "IHV-UPLOAD", "/n", "/e", "--share", "IHV", "/x"]
    )
    settings = nextcloud_push.settings_from(args)
    assert [(s.name, s.sources) for s in settings.shares] == [
        ("IHV-UPLOAD", (Path("/n"), Path("/e"))),
        ("IHV", (Path("/x"),)),
    ]
    with pytest.raises(SystemExit):
        nextcloud_push.parse_args(["--remote", REMOTE, "--share", "IHV"])


@pytest.mark.parametrize(("code", "running"), [(0, True), (1, False), (2, True), (3, True)])
def test_the_client_probe_counts_a_pgrep_error_as_running(
    monkeypatch: pytest.MonkeyPatch, code: int, running: bool
) -> None:
    """Stop the push unless pgrep reports that no Nextcloud process exists."""

    def fake_run(command: Sequence[str], **_: object) -> subprocess.CompletedProcess[str]:
        assert list(command) == ["pgrep", "-x", "Nextcloud"]
        return subprocess.CompletedProcess(command, code, "", "")

    monkeypatch.setattr(nextcloud_push.subprocess, "run", fake_run)
    assert nextcloud_push.nextcloud_client_running() is running


def test_the_client_check_runs_again_before_each_sync(tmp_path: Path) -> None:
    """Stop before the moves or a share's sync when the client starts during the run."""

    answers = iter([False, False, False, True])
    rclone = FakeRclone()
    state = nextcloud_push.run_push(
        _settings(tmp_path), now=NOW, run=rclone, client_running=lambda: next(answers)
    )

    assert state["status"] == "failing"
    assert [command[3] for command in rclone.of("sync")] == ["nextcloud:IHV-UPLOAD"]


def test_the_move_cap_cannot_be_negative() -> None:
    """Reject -1, which rclone reads as no cap."""

    with pytest.raises(SystemExit):
        nextcloud_push.parse_args(
            ["--remote", REMOTE, "--share", "IHV", "/x", "--max-moves", "-1"]
        )


def test_rclone_waits_hours_for_the_server_to_join_a_large_upload(tmp_path: Path) -> None:
    """Give each rclone command a timeout longer than Nextcloud's join of a 42 GB video."""

    settings = _settings(tmp_path)
    nvme = tmp_path / "nvme/IHV-UPLOAD"
    _land(settings.landing_ledger, nvme, ["old.mp4"], at_ns=10)
    rclone = FakeRclone()
    _push(settings, rclone)
    _land(settings.landing_ledger, nvme, ["new.mp4"], at_ns=20)
    _push(settings, rclone, now=NOW + timedelta(minutes=10))

    assert {command[1] for command in rclone.commands} == {"sync", "copy"}
    for command in rclone.commands:
        assert command[command.index("--timeout") + 1] == "3h"


def _moved_to_ihv(tmp_path: Path) -> tuple[nextcloud_push.PushSettings, FakeRclone]:
    """Sync a video in IHV-UPLOAD, then move it on the Mac to IHV, as a sort does."""

    settings = _settings(tmp_path)
    old = tmp_path / "ext/IHV-UPLOAD/_unsorted/I360/VID_005.insv"
    _write(old, b"video", 1_792_239_075)
    rclone = FakeRclone()
    rclone.reports["IHV-UPLOAD"] = ["= _unsorted/I360/VID_005.insv"]
    assert _push(settings, rclone)["status"] == "ok"
    new = tmp_path / "ext/IHV/SORTED/BLOCKS/B-North/i360/VID_005.insv"
    new.parent.mkdir(parents=True)
    old.rename(new)
    rclone.commands.clear()
    rclone.reports = {}
    rclone.log_lines = ["2026/12/16 12:00:01 INFO  : VID_005.insv: Moved (server-side)"]
    return settings, rclone


def test_a_file_moved_to_another_share_moves_on_the_server_before_the_syncs(
    tmp_path: Path,
) -> None:
    """Move the server copy to the new share, so the sync uploads nothing and holds nothing."""

    settings, rclone = _moved_to_ihv(tmp_path)
    state = _push(settings, rclone, now=NOW + timedelta(days=1))

    assert state["status"] == "ok"
    assert [command[1] for command in rclone.commands] == ["move", "sync", "sync"]
    assert rclone.moves == [
        (
            "nextcloud:IHV-UPLOAD/_unsorted/I360",
            "nextcloud:IHV/SORTED/BLOCKS/B-North/i360",
            ["VID_005.insv"],
        )
    ]
    move = rclone.commands[0]
    assert "--ignore-existing" in move
    assert "--no-traverse" in move
    assert state["share_moves"] == {
        "at": (NOW + timedelta(days=1)).isoformat(),
        "planned": 1,
        "moved": 1,
        "error": "",
        "refused_count": 0,
        "refused": [],
    }


def test_a_failed_move_fails_no_run_and_leaves_the_file_to_the_syncs(tmp_path: Path) -> None:
    """Record a failed move, and still sync, which uploads the file and holds its old copy."""

    settings, rclone = _moved_to_ihv(tmp_path)
    rclone.fail_move = True
    state = _push(settings, rclone, now=NOW + timedelta(days=1))

    assert state["status"] == "ok"
    assert len(rclone.of("sync")) == 2
    moves = state["share_moves"]
    assert (moves["planned"], moves["moved"]) == (1, 1)
    assert moves["error"].startswith(
        "move IHV-UPLOAD/_unsorted/I360 to IHV/SORTED/BLOCKS/B-North/i360 failed: "
    )


def test_a_dry_run_plans_the_moves_and_moves_nothing(tmp_path: Path) -> None:
    """Count the moves that a sync review would make, without a server change."""

    settings, rclone = _moved_to_ihv(tmp_path)
    dry = nextcloud_push.PushSettings(**{**settings.__dict__, "dry_run": True})
    state = _push(dry, rclone, now=NOW + timedelta(days=1), force_sync=True)

    assert rclone.moves == []
    assert state["share_moves"]["planned"] == 1


def test_moves_wait_for_a_due_sync(tmp_path: Path) -> None:
    """Plan moves only before a sync, so the 10-minute landing runs never walk the trees."""

    settings, rclone = _moved_to_ihv(tmp_path)
    state = _push(settings, rclone, now=NOW + timedelta(hours=1))

    assert rclone.commands == []
    assert state["share_moves"]["at"] == NOW.isoformat()


def test_a_run_names_its_process_and_phase_while_it_works(tmp_path: Path) -> None:
    """Publish the running process and phase during a sync, and drop them when it ends."""

    settings = _settings(tmp_path)
    rclone = FakeRclone()
    _push(settings, rclone)
    seen: list[dict[str, object]] = []
    rclone.on_sync.append(
        lambda _command: seen.append(json.loads(settings.state_file.read_text())["running"])
    )
    state = _push(settings, rclone, now=NOW + timedelta(days=1))

    started = (NOW + timedelta(days=1)).isoformat()
    assert seen == [
        {"pid": os.getpid(), "started_at": started, "phase": "sync IHV-UPLOAD"},
        {"pid": os.getpid(), "started_at": started, "phase": "sync IHV"},
    ]
    assert "running" not in state
    assert "running" not in json.loads(settings.state_file.read_text())


class LocalServerRclone(FakeRclone):
    """Run each listed copy and move with the real rclone, and a local folder as the server.

    The fake records the other commands. rclone checks its flags before it reads a file, so
    this run fails on a flag set that rclone refuses, as the Mac Studio run did.
    """

    def __init__(self, server: Path) -> None:
        super().__init__()
        binary = shutil.which("rclone")
        assert binary, "These tests need rclone on PATH, as in the CI check image."
        self.binary = binary
        self.server = server

    def __call__(self, command: Sequence[str]) -> None:
        if command[1] not in ("copy", "move"):
            super().__call__(command)
            return
        self.commands.append(list(command))
        local = [self.binary, *(self._local(argument) for argument in command[1:])]
        subprocess.run(local, check=True, capture_output=True, text=True, timeout=60)

    def _local(self, argument: str) -> str:
        if argument.startswith(REMOTE):
            return str(self.server / argument.removeprefix(REMOTE))
        return argument


def test_rclone_copies_the_landed_files_and_leaves_out_excluded_names(tmp_path: Path) -> None:
    """Copy landed files with a flag set that rclone accepts, without the excluded names.

    rclone refuses ``--exclude`` next to ``--files-from-raw``, so the list itself leaves out
    the names that the syncs exclude.
    """

    settings = _settings(tmp_path)
    nvme = tmp_path / "nvme/IHV-UPLOAD"
    server = tmp_path / "server"
    rclone = LocalServerRclone(server)
    _push(settings, rclone)
    landed = ["M3M/a.MP4", "M3M/b.carved-chunking-1-2-3.mp4", "M3M/._a.MP4"]
    for path in landed:
        _write(nvme / path, b"video", 1_792_239_075)
    _land(settings.landing_ledger, nvme, landed, 100)

    state = _push(settings, rclone, now=NOW + timedelta(minutes=10))

    assert state["status"] == "ok", state["reason"]
    copy = rclone.of("copy")[0]
    assert "--exclude" not in copy
    shared = sorted(
        path.relative_to(server / "IHV-UPLOAD").as_posix()
        for path in (server / "IHV-UPLOAD").rglob("*")
        if path.is_file()
    )
    assert shared == ["M3M/a.MP4"]
    assert state["pushed_files"] == 3


# Names that the Windows file name rules of Nextcloud 35 refuse, and near names that it takes.
REFUSED = [
    "Papers/WeatherBench 2: A benchmark.pdf",
    "Papers/GRAF Weather Model | High Resolution.pdf",
    "Papers/Should we trust AI?.pdf",
    "Papers/star*.pdf",
    'Papers/say "hi".pdf',
    "Papers/a<b>.pdf",
    "Papers/back\\slash.pdf",
    "Papers/CON.txt",
    "Papers/aux.tar.gz",
    "Papers/lpt¹.doc",
    "Papers/ends in a dot.",
    "Papers/ends in a space ",
    "Papers/download.PART",
    "Papers/download.filepart",
    "Papers/.htaccess",
    "Bad: folder/inside.pdf",
]
ACCEPTED = [
    "Papers/.con",
    "Papers/console.txt",
    "Papers/com10.txt",
    "Papers/notes.partial",
    "Papers/WeatherBench 2 - A benchmark.pdf",
]


def test_the_syncs_leave_out_each_name_that_nextcloud_refuses(tmp_path: Path) -> None:
    """Run the sync filters in the real rclone, which keeps only the names the server takes.

    On December 25, 2026, 54 papers with ``:``, ``|``, ``?`` or ``*`` in their names failed
    each sync with 400 InvalidPath, so the share stayed out of date.
    """

    binary = shutil.which("rclone")
    assert binary, "These tests need rclone on PATH, as in the CI check image."
    for path in REFUSED + ACCEPTED:
        _write(tmp_path / path, b"paper", 1_792_239_075)

    listed = subprocess.run(
        [binary, "lsf", "-R", "--files-only", *nextcloud_push._exclude_flags(), str(tmp_path)],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert sorted(listed.stdout.splitlines()) == sorted(ACCEPTED)


def test_rclone_copies_no_landed_file_whose_path_nextcloud_refuses(tmp_path: Path) -> None:
    """Leave a landed file out of the copy when the server refuses its name or a folder."""

    settings = _settings(tmp_path)
    nvme = tmp_path / "nvme/IHV-UPLOAD"
    server = tmp_path / "server"
    rclone = LocalServerRclone(server)
    _push(settings, rclone)
    landed = [*REFUSED, "Papers/console.txt"]
    for path in landed:
        _write(nvme / path, b"paper", 1_792_239_075)
    _land(settings.landing_ledger, nvme, landed, 100)

    state = _push(settings, rclone, now=NOW + timedelta(minutes=10))

    assert state["status"] == "ok", state["reason"]
    shared = sorted(
        path.relative_to(server / "IHV-UPLOAD").as_posix()
        for path in (server / "IHV-UPLOAD").rglob("*")
        if path.is_file()
    )
    assert shared == ["Papers/console.txt"]


def test_a_sync_records_the_names_that_nextcloud_refuses(tmp_path: Path) -> None:
    """Name each refused file or folder in the state, to show what stays off the server."""

    settings = _settings(tmp_path)
    rclone = FakeRclone()
    _push(settings, rclone)
    for path in ["Papers/A: B.pdf", "Bad| folder/inside.pdf", "Papers/fine.pdf"]:
        _write(tmp_path / "ext/IHV-UPLOAD" / path, b"paper", 1_792_239_075)

    state = _push(settings, rclone, now=NOW + timedelta(days=1))

    assert state["status"] == "ok"
    moves = state["share_moves"]
    assert (moves["refused_count"], moves["refused"]) == (2, ["A: B.pdf", "Bad| folder"])
    assert "refused=2" in nextcloud_push.summary(state)


def test_a_landed_batch_of_excluded_names_runs_no_copy(tmp_path: Path) -> None:
    """Record a batch of excluded names as sent, and start no rclone copy for it."""

    settings = _settings(tmp_path)
    nvme = tmp_path / "nvme/IHV-UPLOAD"
    rclone = FakeRclone()
    _push(settings, rclone)
    _land(settings.landing_ledger, nvme, ["M3M/.DS_Store"], 100)

    state = _push(settings, rclone, now=NOW + timedelta(minutes=10))
    _push(settings, rclone, now=NOW + timedelta(minutes=20))

    assert state["status"] == "ok"
    assert rclone.of("copy") == []


def test_rclone_moves_a_file_between_shares_with_the_move_flags(tmp_path: Path) -> None:
    """Move a server file to its new share with a flag set that rclone accepts."""

    settings, _fake = _moved_to_ihv(tmp_path)
    server = tmp_path / "server"
    _write(server / "IHV-UPLOAD/_unsorted/I360/VID_005.insv", b"video", 1_792_239_075)
    rclone = LocalServerRclone(server)

    state = _push(settings, rclone, now=NOW + timedelta(days=1))

    assert state["share_moves"]["error"] == ""
    assert "--exclude" not in rclone.of("move")[0]
    assert (server / "IHV/SORTED/BLOCKS/B-North/i360/VID_005.insv").read_bytes() == b"video"
    assert not (server / "IHV-UPLOAD/_unsorted/I360/VID_005.insv").exists()
