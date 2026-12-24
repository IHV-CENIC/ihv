"""Find the files that the Mac moved from one Nextcloud share to another.

The push syncs each share alone, so ``--track-renames`` renames a moved file on the server
only inside one share. A file that the Mac moves to another share would upload again in full,
and its old server copy would go to the hold folder. On December 24, 2026, a sort moved 188 GB
of i360 video from ``IHV-UPLOAD`` to ``IHV`` this way, and the upload ran for 15 hours. The
push moves each such file on the server before the syncs. A server move takes seconds for a
file of any size.

A move pairs a file that a share gained on the Mac with a file that another share lost: the
same name, size, and whole-second time, and no other candidate on either side. The database
of the push says what each share had on the Mac at its last sync.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
import os
from pathlib import Path, PurePosixPath


# A size in bytes and a modification time in whole seconds.
Version = tuple[int, int]


@dataclass(frozen=True)
class ShareMove:
    """One file that the Mac moved from one share to another.

    Attributes:
        source_share: Share that lost the file on the Mac.
        source_path: Path of the file in that share.
        target_share: Share that gained the file on the Mac.
        target_path: Path of the file in that share.
        size: Size of the file in bytes.
    """

    source_share: str
    source_path: str
    target_share: str
    target_path: str
    size: int


@dataclass(frozen=True)
class MoveBatch:
    """The moves from one server folder to another, for one ``rclone move`` command.

    Attributes:
        source: Folder in the source share, as ``share/folder`` or ``share``.
        target: Folder in the target share, as ``share/folder`` or ``share``.
        names: The file names that move. Each file keeps its name.
    """

    source: str
    target: str
    names: tuple[str, ...]


def local_files(
    sources: Sequence[Path], excluded: Callable[[str], bool]
) -> dict[str, Version]:
    """Return each file of a share's trees with its size and time.

    A path in more than one tree takes the version of the first tree, as the union source of
    the sync does. Links and the names that ``excluded`` accepts are left out.

    Raises:
        OSError: When a folder of a tree cannot be read, so a partial listing never makes a
            plan.
    """

    files: dict[str, Version] = {}
    for root in sources:
        for path, version in _walk(root, excluded):
            files.setdefault(path, version)
    return files


def _walk(root: Path, excluded: Callable[[str], bool]) -> Iterable[tuple[str, Version]]:
    folders = [""]
    while folders:
        folder = folders.pop()
        with os.scandir(root / folder) as entries:
            for entry in entries:
                if excluded(entry.name):
                    continue
                path = f"{folder}/{entry.name}" if folder else entry.name
                if entry.is_dir(follow_symlinks=False):
                    folders.append(path)
                elif entry.is_file(follow_symlinks=False):
                    status = entry.stat(follow_symlinks=False)
                    yield path, (status.st_size, status.st_mtime_ns // 1_000_000_000)


def plan_moves(
    local: Mapping[str, Mapping[str, Version]],
    known: Mapping[str, Mapping[str, Version]],
) -> list[ShareMove]:
    """Pair each file that one share gained with the one file that another share lost.

    Args:
        local: Each share's files on the Mac now, from :func:`local_files`.
        known: Each share's files on the Mac at its last sync.

    Returns:
        The moves, sorted by target. A pair needs the same name and size, times at most one
        second apart, and a single candidate on each side. An empty file never moves.
    """

    lost: dict[tuple[str, int], list[tuple[str, str, int]]] = {}
    for share, versions in known.items():
        files = local.get(share, {})
        for path, (size, seconds) in versions.items():
            if size and path not in files:
                lost.setdefault((PurePosixPath(path).name, size), []).append(
                    (share, path, seconds)
                )
    pairs: list[tuple[tuple[str, str, int], str, str, int]] = []
    for share, files in local.items():
        had = known.get(share, {})
        for path, (size, seconds) in files.items():
            if not size or path in had:
                continue
            matches = [
                candidate
                for candidate in lost.get((PurePosixPath(path).name, size), [])
                if candidate[0] != share and abs(candidate[2] - seconds) <= 1
            ]
            if len(matches) == 1:
                pairs.append((matches[0], share, path, size))
    claims: dict[tuple[str, str, int], int] = {}
    for source, *_ in pairs:
        claims[source] = claims.get(source, 0) + 1
    return sorted(
        (
            ShareMove(source[0], source[1], share, path, size)
            for source, share, path, size in pairs
            if claims[source] == 1
        ),
        key=lambda move: (move.target_share, move.target_path),
    )


def move_batches(moves: Iterable[ShareMove]) -> list[MoveBatch]:
    """Group the moves by source folder and target folder, one batch for each pair."""

    groups: dict[tuple[str, str], list[str]] = {}
    for move in moves:
        source = PurePosixPath(move.source_share, move.source_path)
        target = PurePosixPath(move.target_share, move.target_path)
        groups.setdefault((str(source.parent), str(target.parent)), []).append(source.name)
    return [
        MoveBatch(source, target, tuple(sorted(names)))
        for (source, target), names in sorted(groups.items())
    ]


__all__ = ["MoveBatch", "ShareMove", "Version", "local_files", "move_batches", "plan_moves"]
