"""Check the ledger contract between media landing, its writer, and the push, its reader."""

from __future__ import annotations

from pathlib import Path
import sqlite3

import pytest

from storage.scripts.landing.landing_ledger import (
    LandedVersion,
    LocalFile,
    landed_since,
    mark_seeded,
    mark_walked,
    newest_recorded_ns,
    open_ledger,
    read_ledger,
    record_landed,
    record_seed,
    tree_marks,
    unlanded,
    walked_at,
)


def test_the_reader_sees_each_landed_version_with_its_tree_and_no_seed(tmp_path: Path) -> None:
    """A landed version reads back with its tree. A seed counts only for the first mark."""
    path = tmp_path / "state" / "media-landing.sqlite"
    external, internal = Path("/Volumes/IHV-UPLOAD"), Path("/Users/ihv/IHV-UPLOAD")
    with open_ledger(path) as ledger:
        record_seed(ledger, [LocalFile("seeded.mp4", 1, 10, 10)], at_ns=500)
        record_landed(ledger, internal, [LocalFile("b.jpg", 2, 20, 20)], at_ns=100)
        record_landed(
            ledger,
            external,
            [LocalFile("c.jpg", 3, 30, 30), LocalFile("a.jpg", 4, 40, 40)],
            at_ns=100,
        )
        record_landed(ledger, external, [LocalFile("d.jpg", 5, 50, 50)], at_ns=300)
        # The same version again keeps its first record.
        record_landed(ledger, internal, [LocalFile("d.jpg", 5, 50, 50)], at_ns=400)
        ledger.commit()
    assert path.parent.stat().st_mode & 0o777 == 0o700

    with read_ledger(path) as ledger:
        assert newest_recorded_ns(ledger) == 500
        assert landed_since(ledger, 0) == [
            LandedVersion(str(external), "a.jpg", 4, 40, 100),
            LandedVersion(str(internal), "b.jpg", 2, 20, 100),
            LandedVersion(str(external), "c.jpg", 3, 30, 100),
            LandedVersion(str(external), "d.jpg", 5, 50, 300),
        ]
        assert [version.path for version in landed_since(ledger, 300)] == ["d.jpg"]
        assert landed_since(ledger, 301) == []
        with pytest.raises(sqlite3.OperationalError):
            ledger.execute("DELETE FROM landed")


def test_a_walk_lands_only_the_versions_that_the_ledger_lacks(tmp_path: Path) -> None:
    """A changed size or modification time is a new version. Tree marks keep each time."""
    root = tmp_path / "tree"
    with open_ledger(tmp_path / "ledger.sqlite") as ledger:
        assert newest_recorded_ns(ledger) == 0
        assert tree_marks(ledger, root) == (None, None)
        record_seed(ledger, [LocalFile("a.jpg", 1, 10, 10)], at_ns=1)
        walked = [
            LocalFile("c.jpg", 1, 10, 10),
            LocalFile("a.jpg", 1, 10, 99),
            LocalFile("a2.jpg", 1, 10, 10),
            LocalFile("a.jpg", 1, 11, 10),
        ]
        # Path order is byte order, so a.jpg sorts before a2.jpg.
        assert unlanded(ledger, walked) == [walked[3], walked[2], walked[0]]
        mark_seeded(ledger, root, 2_000_000_000)
        mark_walked(ledger, root, 3_000_000_000)
        assert tree_marks(ledger, root) == (2_000_000_000, 3_000_000_000)
        assert walked_at(ledger) == {str(root): "1970-01-01T00:00:03+00:00"}


def test_the_reader_never_creates_a_ledger(tmp_path: Path) -> None:
    """The push opens the ledger read-only, so a missing file stays missing."""
    path = tmp_path / "missing.sqlite"
    with pytest.raises(sqlite3.OperationalError), read_ledger(path):
        pass
    assert not path.exists()
