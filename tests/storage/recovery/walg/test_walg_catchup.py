"""Tests of the catch-up fetch of archived WAL into a stopped standby."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from storage.recovery.walg import walg_catchup
from storage.recovery.walg.walg_catchup import (
    NOT_IN_ARCHIVE,
    SEGMENT_BYTES,
    catch_up,
    next_segment,
)


def _archive(names: list[str], *, size: int = SEGMENT_BYTES):
    """Return a fetch that serves ``names`` with ``size`` bytes and answers 74 for others."""
    calls: list[str] = []

    def fetch(segment: str, target: Path) -> tuple[int, str]:
        calls.append(segment)
        if segment not in names:
            return NOT_IN_ARCHIVE, f"Archive '{segment}' does not exist."
        target.write_bytes(b"\0" * size)
        return 0, ""

    return fetch, calls


def _plenty(_: Path) -> int:
    """Report much more free space than any test fetches."""
    return 100 * SEGMENT_BYTES


def test_next_segment_counts_within_a_log_and_starts_the_next_log_after_ff():
    """The segment after ...FF is segment 0 of the next log, on the same timeline."""
    assert next_segment("0000000B0000009500000073") == "0000000B0000009500000074"
    assert next_segment("0000000B00000090000000FF") == "0000000B0000009100000000"


@pytest.mark.parametrize("name", ["0000000B000000950000007", "0000000b0000009500000073", "x"])
def test_next_segment_rejects_a_name_that_is_not_a_segment(name):
    """A short, lower-case, or other name is no WAL segment name."""
    with pytest.raises(ValueError):
        next_segment(name)


def test_catch_up_fetches_each_segment_in_order_until_the_archive_ends(tmp_path):
    """Each segment lands under its own name with mode 0600, and no temporary file stays."""
    names = [
        "0000000B00000090000000FE",
        "0000000B00000090000000FF",
        "0000000B0000009100000000",
    ]
    fetch, calls = _archive(names)

    receipt = catch_up(
        names[0], tmp_path, fetch=fetch, free=_plenty, reserve_bytes=0, max_segments=10
    )

    assert receipt == {
        "first": names[0],
        "fetched": 3,
        "last": names[-1],
        "next": "0000000B0000009100000001",
        "stoppedBy": "end",
    }
    assert calls == [*names, "0000000B0000009100000001"]
    assert sorted(p.name for p in tmp_path.iterdir()) == names
    assert all((tmp_path / n).stat().st_mode & 0o777 == 0o600 for n in names)


def test_catch_up_stops_before_a_segment_would_cut_into_the_reserve(tmp_path):
    """With room for two segments above the reserve, the run fetches two and names the next."""
    names = [f"0000000B000000950000000{i}" for i in range(5)]
    fetch, _ = _archive(names)
    reserve = SEGMENT_BYTES

    def free(path: Path) -> int:
        return reserve + 3 * SEGMENT_BYTES - sum(p.stat().st_size for p in path.iterdir())

    receipt = catch_up(
        names[0], tmp_path, fetch=fetch, free=free, reserve_bytes=reserve, max_segments=10
    )

    assert (receipt["stoppedBy"], receipt["fetched"]) == ("space", 3)
    assert receipt["next"] == names[3]


def test_catch_up_stops_at_its_segment_limit(tmp_path):
    """The run fetches no more than ``max_segments`` and names the next segment."""
    names = [f"0000000B000000950000000{i}" for i in range(5)]
    fetch, calls = _archive(names)

    receipt = catch_up(
        names[0], tmp_path, fetch=fetch, free=_plenty, reserve_bytes=0, max_segments=2
    )

    assert (receipt["stoppedBy"], receipt["fetched"], receipt["next"]) == (
        "limit",
        2,
        names[2],
    )
    assert calls == names[:2]


def test_catch_up_stops_on_another_fetch_failure_and_removes_the_partial_file(tmp_path):
    """An exit other than 0 or 74 is an error, and the temporary file goes away."""

    def fetch(segment: str, target: Path) -> tuple[int, str]:
        target.write_bytes(b"\0" * 10)
        return 1, "ERROR: connection reset\n"

    receipt = catch_up(
        "0000000B0000009500000001",
        tmp_path,
        fetch=fetch,
        free=_plenty,
        reserve_bytes=0,
        max_segments=10,
    )

    assert receipt["stoppedBy"] == "error"
    assert (
        receipt["error"]
        == "0000000B0000009500000001: exit 1, size None: ERROR: connection reset"
    )
    assert receipt["fetched"] == 0 and receipt["next"] == "0000000B0000009500000001"
    assert list(tmp_path.iterdir()) == []


def test_catch_up_refuses_a_segment_of_the_wrong_size(tmp_path):
    """A fetch that exits 0 with a short file is an error, and the file replaces nothing."""
    fetch, _ = _archive(["0000000B0000009500000001"], size=SEGMENT_BYTES - 1)

    receipt = catch_up(
        "0000000B0000009500000001",
        tmp_path,
        fetch=fetch,
        free=_plenty,
        reserve_bytes=0,
        max_segments=10,
    )

    assert receipt["stoppedBy"] == "error"
    assert f"size {SEGMENT_BYTES - 1}" in receipt["error"]
    assert list(tmp_path.iterdir()) == []


def test_catch_up_replaces_a_file_of_the_same_name(tmp_path):
    """A recycled or partial file under a needed name gives way to the archived segment."""
    name = "0000000B0000009500000001"
    (tmp_path / name).write_bytes(b"old")
    fetch, _ = _archive([name])

    catch_up(name, tmp_path, fetch=fetch, free=_plenty, reserve_bytes=0, max_segments=1)

    assert (tmp_path / name).stat().st_size == SEGMENT_BYTES


def test_catch_up_rejects_a_bad_first_name_before_any_fetch(tmp_path):
    """A first name that is no segment raises before the archive is read."""
    fetch, calls = _archive([])

    with pytest.raises(ValueError):
        catch_up("nope", tmp_path, fetch=fetch, free=_plenty, reserve_bytes=0, max_segments=1)
    assert calls == []


def test_main_prints_the_receipt_and_fails_only_after_an_error(tmp_path, monkeypatch, capsys):
    """The command exits 0 at the end of the archive and 1 after a failed fetch."""
    fetch, _ = _archive(["0000000B0000009500000001"])
    monkeypatch.setattr(walg_catchup, "run_fetch", fetch)
    monkeypatch.setattr(walg_catchup, "free_bytes", _plenty)

    status = walg_catchup.main(
        ["--first", "0000000B0000009500000001", "--pg-wal", str(tmp_path)]
    )

    assert status == 0
    assert json.loads(capsys.readouterr().out)["stoppedBy"] == "end"

    monkeypatch.setattr(walg_catchup, "run_fetch", lambda segment, target: (1, "boom"))
    status = walg_catchup.main(
        ["--first", "0000000B0000009500000002", "--pg-wal", str(tmp_path)]
    )

    assert status == 1
    assert json.loads(capsys.readouterr().out)["stoppedBy"] == "error"


def test_main_refuses_a_missing_wal_folder(tmp_path):
    """The command stops with a usage error when the WAL folder is absent."""
    with pytest.raises(SystemExit):
        walg_catchup.main(
            ["--first", "0000000B0000009500000001", "--pg-wal", str(tmp_path / "x")]
        )
