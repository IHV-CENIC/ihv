"""Own the media-landing ledger: the SQLite record of each file version that landed in S3.

Media landing writes the ledger, and the Nextcloud push reads it. The ``landed`` table keeps
one row for each file version, keyed by path, size, and modification time, with its source and
the start of the run that recorded it. A seed row records a version that the nightly upload
already copied. A landed row records a version that landing copied, and names the tree that it
came from. The ``trees`` table keeps the seed time and the last completed walk of each tree.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

_SEED_SOURCE = "seed"
_LANDED_PREFIX = "landed:"


@dataclass(frozen=True, slots=True)
class LocalFile:
    """One regular file in a tree, with the stat fields that selection uses."""

    path: str
    size: int
    mtime_ns: int
    ctime_ns: int


@dataclass(frozen=True, slots=True)
class LandedVersion:
    """One file version that landing copied, with the tree it came from.

    Attributes:
        root: The tree that holds the file.
        path: The file's tree-relative POSIX path.
        size: Size in bytes.
        mtime_ns: Modification time in nanoseconds.
        recorded_at_ns: Start of the landing run that recorded the version.
    """

    root: str
    path: str
    size: int
    mtime_ns: int
    recorded_at_ns: int


@contextmanager
def open_ledger(path: Path) -> Iterator[sqlite3.Connection]:
    """Open the ledger for writing, and create its folder and tables when they are missing.

    The folder gets mode 0700, because it is the private IHV state folder.

    Args:
        path: The ledger file.

    Yields:
        The connection. The caller commits.
    """

    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(path)) as ledger:
        ledger.execute(
            "CREATE TABLE IF NOT EXISTS landed (path TEXT NOT NULL, size INTEGER NOT NULL, "
            "mtime_ns INTEGER NOT NULL, source TEXT NOT NULL, "
            "recorded_at_ns INTEGER NOT NULL, "
            "PRIMARY KEY (path, size, mtime_ns)) WITHOUT ROWID"
        )
        ledger.execute(
            "CREATE TABLE IF NOT EXISTS trees "
            "(root TEXT PRIMARY KEY, seeded_at_ns INTEGER, walked_at_ns INTEGER)"
        )
        yield ledger


@contextmanager
def read_ledger(path: Path) -> Iterator[sqlite3.Connection]:
    """Open an existing ledger read-only, so a reader never creates or changes it.

    Args:
        path: The ledger file.

    Yields:
        The read-only connection.

    Raises:
        sqlite3.OperationalError: If the file does not exist.
    """

    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as ledger:
        yield ledger


def unlanded(ledger: sqlite3.Connection, files: Iterable[LocalFile]) -> list[LocalFile]:
    """Return the walked files whose exact version is not in the ledger, in path order."""

    ledger.execute(
        "CREATE TEMP TABLE IF NOT EXISTS walked "
        "(path TEXT, size INTEGER, mtime_ns INTEGER, ctime_ns INTEGER)"
    )
    ledger.execute("DELETE FROM walked")
    ledger.executemany(
        "INSERT INTO walked VALUES (?, ?, ?, ?)",
        ((f.path, f.size, f.mtime_ns, f.ctime_ns) for f in files),
    )
    rows = ledger.execute(
        "SELECT w.path, w.size, w.mtime_ns, w.ctime_ns FROM walked w WHERE NOT EXISTS "
        "(SELECT 1 FROM landed l WHERE l.path = w.path AND l.size = w.size "
        "AND l.mtime_ns = w.mtime_ns) ORDER BY w.path"
    ).fetchall()
    ledger.execute("DELETE FROM walked")
    return [LocalFile(*row) for row in rows]


def record_seed(ledger: sqlite3.Connection, files: Sequence[LocalFile], *, at_ns: int) -> None:
    """Record versions that the nightly upload already copied. A known version stays."""

    _record(ledger, files, _SEED_SOURCE, at_ns)


def record_landed(
    ledger: sqlite3.Connection, root: Path, files: Sequence[LocalFile], *, at_ns: int
) -> None:
    """Record versions that landing copied from one tree. A known version stays."""

    _record(ledger, files, f"{_LANDED_PREFIX}{root}", at_ns)


def _record(
    ledger: sqlite3.Connection, files: Sequence[LocalFile], source: str, at_ns: int
) -> None:
    ledger.executemany(
        "INSERT OR IGNORE INTO landed VALUES (?, ?, ?, ?, ?)",
        ((f.path, f.size, f.mtime_ns, source, at_ns) for f in files),
    )


def tree_marks(ledger: sqlite3.Connection, root: Path) -> tuple[int | None, int | None]:
    """Return the seed time and the last completed walk of one tree, in nanoseconds."""

    row = ledger.execute(
        "SELECT seeded_at_ns, walked_at_ns FROM trees WHERE root = ?", (str(root),)
    ).fetchone()
    return (row[0], row[1]) if row else (None, None)


def mark_seeded(ledger: sqlite3.Connection, root: Path, at_ns: int) -> None:
    """Record that one tree's seed walk finished."""

    ledger.execute(
        "INSERT INTO trees (root, seeded_at_ns) VALUES (?, ?) "
        "ON CONFLICT (root) DO UPDATE SET seeded_at_ns = excluded.seeded_at_ns",
        (str(root), at_ns),
    )


def mark_walked(ledger: sqlite3.Connection, root: Path, at_ns: int) -> None:
    """Record that one tree's walk and copy finished."""

    ledger.execute(
        "INSERT INTO trees (root, walked_at_ns) VALUES (?, ?) "
        "ON CONFLICT (root) DO UPDATE SET walked_at_ns = excluded.walked_at_ns",
        (str(root), at_ns),
    )


def walked_at(ledger: sqlite3.Connection) -> dict[str, str]:
    """Return the last completed walk of each tree as RFC 3339 UTC, for the watchdog."""

    return {
        root: datetime.fromtimestamp(walked_ns / 1e9, timezone.utc).isoformat()
        for root, walked_ns in ledger.execute(
            "SELECT root, walked_at_ns FROM trees WHERE walked_at_ns IS NOT NULL ORDER BY root"
        )
    }


def newest_recorded_ns(ledger: sqlite3.Connection) -> int:
    """Return the newest record time of any version, seed or landed, or 0 when none exists."""

    (newest,) = ledger.execute("SELECT MAX(recorded_at_ns) FROM landed").fetchone()
    return newest or 0


def landed_since(ledger: sqlite3.Connection, mark_ns: int) -> list[LandedVersion]:
    """Return the landed versions recorded at or after a mark, oldest record first.

    Seed rows stay out, because the nightly upload copied those versions. Versions with the
    same record time come in path order.
    """

    rows = ledger.execute(
        "SELECT source, path, size, mtime_ns, recorded_at_ns FROM landed "
        "WHERE source LIKE ? AND recorded_at_ns >= ? ORDER BY recorded_at_ns, path",
        (f"{_LANDED_PREFIX}%", mark_ns),
    ).fetchall()
    return [
        LandedVersion(source.removeprefix(_LANDED_PREFIX), path, size, mtime_ns, recorded_at)
        for source, path, size, mtime_ns, recorded_at in rows
    ]
